from openeda.dse import pareto_front


def test_pareto_front_and_hard_constraints():
    rows=[
        {"id":"a","power_w":1.0,"area":100,"worst_setup_slack":0.10},
        {"id":"b","power_w":0.9,"area":110,"worst_setup_slack":0.11},
        {"id":"c","power_w":1.2,"area":120,"worst_setup_slack":0.05},
        {"id":"bad","power_w":0.5,"area":80,"worst_setup_slack":-0.01},
    ]
    r=pareto_front(rows,constraints={"worst_setup_slack":{"min":0.0}})
    ids={x['id'] for x in r['pareto_front']}
    assert ids=={'a','b'}
    bad=next(x for x in r['results'] if x['id']=='bad')
    assert not bad['feasible']
    c=next(x for x in r['results'] if x['id']=='c')
    assert c['dominated_by']
