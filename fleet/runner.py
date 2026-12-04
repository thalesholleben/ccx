"""Um runner por ticket, dono exclusivo de seu perfil e da árvore de CLI."""
import collections
import json
import sqlite3
import subprocess
import threading
import time

import ccx
from . import processes, providers
from .store import event


def _persistente(fn, tentativas=120, espera=1.0):
    """Repete `fn` enquanto o SQLite da frota estiver travado por outro processo.

    Uma trava que passa do `timeout` da conexao levantava `OperationalError` no
    laco de espera do runner; o `except` generico marcava `runner_interrupted` e a
    saida do runner fechava o Job Object, matando o CLI filho no meio do trabalho.
    Em 28/09/2026 isso derrubou quatro agentes de uma vez, duas vezes no mesmo dia.
    O filho nunca e abandonado por falha de leitura ou escrita de estado."""
    for tentativa in range(tentativas):
        try:
            return fn()
        except sqlite3.OperationalError:
            if tentativa == tentativas - 1:
                raise
            time.sleep(espera)


SAFE = frozenset('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-.')


def _label(value):
    return value if isinstance(value, str) and 0 < len(value) <= 64 and set(value) <= SAFE else None


class Output:
    """Lê o stream do CLI. A falha do stream é pegajosa; a do `result` vem só do último.

    Com tarefa em segundo plano, `claude -p` emite um `result` prematuro, espera o
    `task_notification`, roda outro turno e emite o `result` final. Qualquer `result`
    após o primeiro marcava falha e descartava respostas válidas (cli_reported_error).
    """

    def __init__(self, provider):
        self.provider = provider
        self.terminal = False
        self.stream_rules = []
        self.result_failed = False
        self.results = 0
        self.pending = set()
        self.trace = collections.deque(maxlen=20)
        self.text = ''
        self.session = None
        self.auth_error = None

    def fail(self, rule):
        if rule not in self.stream_rules:
            self.stream_rules.append(rule)

    @property
    def rules(self):
        return self.stream_rules + ['result_error']*self.result_failed + ['background_pending']*bool(self.pending)

    @property
    def failed(self):
        return bool(self.stream_rules) or self.result_failed or bool(self.pending)

    def diagnostics(self):
        return {'failure_rules':self.rules,'results':self.results,'pending_tasks':len(self.pending),'events':list(self.trace)}

    def accept(self, item):
        kind = item.get('type')
        subtype = item.get('subtype')
        # Só a forma do evento, nunca conteúdo: vai para o result.json como prova.
        step = {'type':_label(kind),'subtype':_label(subtype)}
        if isinstance(item.get('is_error'),bool): step['is_error'] = item['is_error']
        self.trace.append({key:value for key,value in step.items() if value is not None})
        error=item.get('error')
        code=error.get('code',error.get('type')) if isinstance(error,dict) else error
        status=item.get('status_code')
        if isinstance(error,dict): status=error.get('status_code',status)
        if code in ('authentication_error','invalid_grant','unauthorized','token_expired','invalid_api_key') or kind=='authentication_error' or status in (401,403):
            self.auth_error='http_403' if status==403 else 'http_401'
            self.fail('auth_error')
        if kind=='error': self.fail('error_event')
        if self.provider == 'claude':
            if kind == 'system' and subtype == 'init':
                self.session = item.get('session_id')
            if kind == 'system' and subtype in ('task_started','task_notification'):
                task = item.get('task_id')
                if isinstance(task,str) and task:
                    if subtype == 'task_started': self.pending.add(task)
                    else: self.pending.discard(task)
            if kind == 'result':
                self.terminal = True
                self.results += 1
                self.result_failed = item.get('is_error') is not False or subtype != 'success'
                self.text = item.get('result', '')
                if isinstance(item.get('structured_output'),dict):
                    self.text = json.dumps(item['structured_output'],ensure_ascii=False)
                self.session = item.get('session_id', self.session)
        else:
            if kind == 'thread.started':
                self.session = item.get('thread_id')
            if kind == 'turn.failed':
                self.fail('turn_failed')
            if kind == 'turn.completed':
                if self.terminal:
                    self.fail('duplicate_turn')
                self.terminal = True
        if not isinstance(self.text, str) or len(self.text) > 8_000_000:
            self.fail('output_too_large')
            self.text = ''
        if self.session is not None and (not isinstance(self.session, str) or len(self.session) > 120 or
                                        any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in self.session)):
            self.session = None


def consume(stream, output):
    try:
        while True:
            line = stream.readline(8_000_001)
            if not line:
                return
            if len(line) > 8_000_000:
                output.fail('output_too_large')
                # Drain excess without parsing or retaining arbitrary output.
                while line and not line.endswith(b'\n'):
                    line = stream.readline(8_000_001)
                continue
            if line.strip():
                try:
                    item = json.loads(line)
                    if not isinstance(item, dict):
                        raise ValueError()
                    output.accept(item)
                except (ValueError, TypeError, AttributeError):
                    output.fail('invalid_json')
    except Exception:
        output.fail('stream_read_error')


def finish(store, job_id, state, reason='', code=None, session=None, *, auth_error=None):
    with store.transaction() as db:
        db.execute('UPDATE jobs SET state=?,reason=?,finished=?,exit_code=?,session=? WHERE id=?',
                   (state,reason,time.time(),code,session,job_id))
        if auth_error:
            worker=db.execute('SELECT worker_id FROM jobs WHERE id=?',(job_id,)).fetchone()[0]
            providers.auth_failure(db,worker,auth_error)
        event(db, state, job_id)


def run(store, job_id, ticket):
    job = store.one('SELECT * FROM jobs WHERE id=?', (job_id,))
    try:
        with processes.waiting_lock(store.root/'locks'/f"worker-{job['worker_id']}.lock"):
            return run_locked(store,job,ticket)
    except BlockingIOError:
        with store.transaction() as db:
            changed=db.execute("UPDATE jobs SET state='failed',reason='profile_busy_before_start',finished=? WHERE id=? AND ticket=? AND state='starting' AND pid IS NULL",
                               (time.time(),job_id,ticket)).rowcount
            if changed:
                event(db,'profile_busy_before_start',job_id)
        return 2


def run_locked(store, job, ticket):
    job_id=job['id']
    own = processes.identity()
    # Lock acquired before claiming ticket; duplicate runners never touch a running CLI.
    with store.transaction() as db:
        current=db.execute('SELECT * FROM jobs WHERE id=?',(job_id,)).fetchone()
        if current['state']=='starting' and current['ticket']==ticket and not current['pid'] and current['cancel']:
            db.execute("UPDATE jobs SET state='cancelled',finished=?,reason='operator_cancelled' WHERE id=?",(time.time(),job_id))
            return 130
        claimed = db.execute("UPDATE jobs SET state='running',pid=?,marker=? WHERE id=? AND ticket=? AND state='starting' AND pid IS NULL AND cancel=0",
                             (own['pid'],own['process_start'],job_id,ticket)).rowcount
        if not claimed:
            return 3
        db.execute('UPDATE workers SET pid=?,marker=? WHERE id=?', (own['pid'],own['process_start'],job['worker_id']))
        event(db,'runner_started',job_id)
    tree = None
    spawned = False
    try:
        tree = processes.ProcessTree()
        options = json.loads(job['options'])
        home = store.home(job['worker_id'])
        providers.sync_profile(job['provider'],home,store.local_defaults())
        providers.prepare_idle(store,job['worker_id'])
        folder = store.root / 'jobs' / job_id
        prompt = ccx.read_json(folder / 'input.json')['prompt']
        result_path = folder / 'last-message.txt'
        argv = providers.command(job['provider'],options,job['cwd'],result_path)
        child = subprocess.Popen(argv, cwd=job['cwd'], env=providers.environment(job['provider'],home,options['guards']),
                                 stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                                 creationflags=subprocess.CREATE_NO_WINDOW if __import__('os').name=='nt' else 0)
        spawned = True
        output = Output(job['provider'])
        reader = threading.Thread(target=consume,args=(child.stdout,output),daemon=True)
        reader.start()
        def send():
            try:
                child.stdin.write(prompt.encode('utf-8'))
                child.stdin.close()
            except (OSError, BrokenPipeError):
                output.fail('stdin_write_failed')
        writer = threading.Thread(target=send,daemon=True)
        writer.start()
        while child.poll() is None:
            try:
                current = store.one('SELECT cancel FROM jobs WHERE id=?', (job_id,))
            except sqlite3.OperationalError:
                # Trava momentanea do SQLite da frota: o filho segue trabalhando.
                time.sleep(1)
                continue
            if current['cancel']:
                def marcar_cancelamento():
                    with store.transaction() as db:
                        db.execute("UPDATE jobs SET state='cancelling',reason='operator_cancelled' WHERE id=?",(job_id,))
                _persistente(marcar_cancelamento)
                tree.terminate()  # Includes this runner; reconciliation confirms actual death.
                return 130
            time.sleep(.25)
        writer.join(2)
        reader.join(5)
        if reader.is_alive() or writer.is_alive():
            output.fail('stream_unfinished')
        if job['provider'] == 'codex' and result_path.is_file() and result_path.stat().st_size <= 8_000_000:
            output.text = result_path.read_text(encoding='utf-8')
        success = child.returncode == 0 and output.terminal and not output.failed and bool(output.text.strip())
        reason = ('' if success else 'cli_exit_nonzero' if child.returncode else 'cli_terminal_missing' if not output.terminal else
                  'cli_reported_error' if output.stream_rules or output.result_failed else
                  'cli_background_pending' if output.pending else 'cli_empty_result')
        ccx.write_json(folder / 'result.json', {'text':output.text, 'session':output.session,
                                                'diagnostics':{'reason':reason,**output.diagnostics()}})
        cancelled = _persistente(lambda: store.one('SELECT cancel FROM jobs WHERE id=?',(job_id,)))['cancel']
        _persistente(lambda: finish(store,job_id,'cancelled' if cancelled else ('completed' if success else 'needs_attention'),
                                    'operator_cancelled' if cancelled else reason,child.returncode,output.session,auth_error=output.auth_error))
        return 0 if success and not cancelled else 1
    except providers.AuthError as exc:
        _persistente(lambda: finish(store,job_id,'failed',str(exc),auth_error=str(exc)))
        return 1
    except Exception:
        _persistente(lambda: finish(store,job_id,'needs_attention' if spawned else 'failed',
                                    'runner_interrupted' if spawned else 'preflight_failed'))
        return 1
    finally:
        # Process exit closes the Job handle and kills any leftover descendants.
        # Keep the worker reserved until a reconciler verifies process death.
        pass
