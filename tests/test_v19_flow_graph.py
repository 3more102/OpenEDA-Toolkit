from openeda.flow_graph import build_flow_graph, write_flow_graph


def test_flow_graph_statuses_and_edges(tmp_path):
    report={'project':'chip','success':False,'stages':{
      'frontend':{'success':True,'backend':'openeda'},
      'synth':{'success':True,'skipped':True,'reason':'dry run'},
      'sta':{'success':False,'backend':'openeda'},
    }}
    g=build_flow_graph(report)
    assert [n['status'] for n in g['nodes']] == ['passed','skipped','failed']
    assert g['edges'] == [{'from':'frontend','to':'synth'},{'from':'synth','to':'sta'}]
    out=write_flow_graph(report,tmp_path/'flow.html')
    text=out.read_text()
    assert 'OpenEDA Flow Graph' in text and 'frontend' in text and 'FAILED' in text
