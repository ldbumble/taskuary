"""A START FROM AN ITEM, IN THE DEMO WORLD (browser/item-start.mjs; TASKUARY_FIXTURE_ITEMS=1 - a dev tool, never set in CI).

The demo refuses every agent start ("the agents here are recordings"), so his words typed on an Advisor idea, an FYI, a report, a dashboard or a
routine's run could not be recorded there. Here the start is let through and the agent is a stand-in brain that answers after `TASKUARY_FIXTURE_ITEMS_DELAY`
seconds (1.5 by default) - nothing leaves the machine. `/api/fixture/idea` raises an Advisor idea on the rail. The people are invented."""
import os, time
from datetime import datetime


def install(app, store):
    from fastapi import Body
    from taskuary import demo, funnel, general, llm
    path_refuse, refuse = demo.refuse, demo.refuse_op
    demo.refuse = lambda method, path, *a, **k: '' if method == 'POST' and path in ('/api/fixture/idea', '/api/fixture/routine-run') else path_refuse(method, path, *a, **k)
    demo.refuse_op = lambda op: '' if (op or {}).get('kind') in ('task.create_from_message', 'idea.act', 'task.create_from_text', 'dispatch.prepare') else refuse(op)
    delay = float(os.environ.get('TASKUARY_FIXTURE_ITEMS_DELAY') or 1.5)
    def brain(system, user, **kw):
        time.sleep(delay)
        return 'I read it and started on what you asked.'
    general.provider_options = lambda s: [{'pick': 'connector:1', 'label': 'Northwind AI', 'model': '', 'type': 'openai'}]
    general.default_pick = lambda s, task=None, level=True: 'connector:1'
    llm.build_llm = lambda *a, **k: brain

    @app.post('/api/fixture/idea')
    def fixture_idea(body: dict = Body(...)):
        # ...its kind and action as the body gives them: the Advisor's quiet line is an idea of its own kind, its why the looks behind it
        i = store.upsert_idea({'key': body.get('key') or 'idea:pilot-check', 'kind': body.get('kind') or 'idea', 'sig': 'p',
                               'text': body.get('text') or 'Give Finance an acceptance check for the ledger pilot',
                               'action': body.get('action') or {'suggest': 'Write the three checks Erin Blake signs off on.'}}, datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        funnel.invalidate()
        return {'ideaId': i['IdeaId'], 'key': i['Key']}

    @app.post('/api/fixture/routine-run')
    def fixture_routine_run(body: dict = Body(...)):
        "A run of an agent routine, filed as its report is - the demo's routines are all reports and dashboards."
        import json
        at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        sid = store.save_source({'Channel': 'report', 'Address': 'Weekly vendor watch', 'Owner': 'owner', 'Active': 1,
                                 'ConfigJson': json.dumps({'type': 'agent', 'title': 'Weekly vendor watch', 'ai_prompt': 'Watch the vendors for price changes'})}, 'owner')
        m = store.add_message({'ExternalId': f'run-{at}', 'Channel': 'report', 'ConversationId': f'report:{sid}', 'SourceName': 'Weekly vendor watch',
                               'Subject': 'Weekly vendor watch - Payworth raised its price', 'FromName': 'Weekly vendor watch', 'SentAt': at,
                               'BodyText': 'Payworth raised its per-seat price by 8% from January.', 'Status': 'feed'})
        store.add_route(m, None, 'feed', None, 'a report you set up', [], 'feed')
        store.reconcile_processing_membership(); funnel.invalidate()
        return {'messageId': m, 'sourceId': sid}
