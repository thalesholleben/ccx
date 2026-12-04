"""Admissão e escolha de conta numa única transação.

Não existe custo por tarefa. Uma conta recebe trabalho enquanto todas as janelas
que valem para o job estão abaixo do limite de admissão (100 - margem); a margem
absorve o trabalho que passa. Entre as admissíveis vence a mais folgada; contas
a até TIE_POINTS da mais folgada empatam, e vence a que reseta primeiro."""
import json
import time
import uuid

from .store import Store, event, overlaps

FRESH_SECONDS = 600
TIE_POINTS = 5


def exclusive(options):
    # Jobs written before the 'exclusive' option: every writer was exclusive.
    return options.get('exclusive', options['permission'] == 'write')


def applicable(window, model):
    scope = window.get('model')
    if not scope or scope == '*':
        return True
    return scope.lower() in model.lower()


def headroom(cell, windows, model):
    """(folga, reset) da janela mais apertada que vale para o modelo, ou None.

    Folga = (100 - margem) - uso, em pontos percentuais da própria conta. Se duas
    janelas empatam como as mais apertadas, vale o reset mais tardio: a conta só
    sai desse aperto quando as duas renovarem. Reset nulo conta como o mais distante."""
    tightest = None
    for window in windows:
        if not applicable(window, model):
            continue
        slack = 100 - cell['reserve'] - window['used']
        reset = float('inf') if window['reset'] is None else window['reset']
        if tightest is None or (slack, -reset) < (tightest[0], -tightest[1]):
            tightest = (slack, reset)
    return tightest


def admission(cell, windows, model, now):
    """((folga, reset), '') se a conta pode receber o job agora; senão (None, motivo)."""
    if cell['paused']:
        return None, 'paused'
    if cell['auth'] != 'ready':
        return None, cell['auth']
    if not windows or not 0 <= now - cell['observed'] <= FRESH_SECONDS:
        return None, 'quota_stale'
    if any(applicable(window, model) and window['reset'] is not None and window['reset'] <= now for window in windows):
        return None, 'awaiting_reset_measurement'
    tightest = headroom(cell, windows, model)
    if tightest is None:
        return None, 'quota_unknown'
    if tightest[0] <= 0:
        return None, 'limit_reached'
    return tightest, ''


def dispatch(store: Store, now=None):
    now = time.time() if now is None else now
    with store.transaction() as db:
        service = db.execute('SELECT * FROM service').fetchone()
        if service['stop']:
            return None
        active = [dict(row) for row in db.execute('SELECT jobs.* FROM jobs JOIN workers ON workers.job_id=jobs.id')]
        # Terminal runners retain their worker until process death is reconciled.
        cells = [dict(row) for row in db.execute('SELECT * FROM cells ORDER BY id')]
        for job in db.execute("SELECT * FROM jobs WHERE state='queued' AND cancel=0 ORDER BY priority DESC,created,id").fetchall():
            options = json.loads(job['options'])
            if any(overlaps(job['cwd'], other['cwd']) and
                   (exclusive(options) or exclusive(json.loads(other['options']))) for other in active):
                db.execute("UPDATE jobs SET reason='workspace_busy' WHERE id=?", (job['id'],))
                continue
            candidates, reasons = [], []
            for cell in cells:
                if cell['provider'] != job['provider'] or options['cell'] not in (None,cell['id']):
                    continue
                workers = db.execute('SELECT * FROM workers WHERE cell_id=? ORDER BY id', (cell['id'],)).fetchall()
                free = [worker for worker in workers if not worker['job_id'] and not worker['login'] and worker['auth']=='ready' and worker['retry_after']<=now]
                if not free:
                    reasons.append('workers_busy' if any(worker['auth']=='ready' for worker in workers) else 'waiting_auth')
                    continue
                result, reason = admission(cell, json.loads(cell['windows']), options['model'], now)
                if result is None:
                    reasons.append(reason)
                    continue
                slack, reset = result
                candidates.append((slack, reset, cell['last_dispatch'], cell['id'], free[0]['id']))
            if not candidates:
                db.execute('UPDATE jobs SET reason=? WHERE id=?', (reasons[0] if reasons else 'no_cells', job['id']))
                continue
            best = max(candidate[0] for candidate in candidates)
            tied = [candidate for candidate in candidates if candidate[0] >= best - TIE_POINTS]
            _,_,_,cell_id,worker_id = min(tied, key=lambda item:item[1:4])
            ticket = uuid.uuid4().hex
            db.execute("UPDATE jobs SET state='starting',reason='',worker_id=?,cell_id=?,ticket=?,started=? WHERE id=?",
                       (worker_id,cell_id,ticket,now,job['id']))
            db.execute('UPDATE workers SET job_id=? WHERE id=?', (job['id'],worker_id))
            db.execute('UPDATE cells SET last_dispatch=? WHERE id=?', (now,cell_id))
            event(db, 'dispatched', job['id'])
            return dict(db.execute('SELECT * FROM jobs WHERE id=?', (job['id'],)).fetchone())
        return None
