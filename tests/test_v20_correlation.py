from openeda.correlation import correlate_timing, normalize_timing_result


def test_timing_correlation_pass_and_path_match():
    ref={"worst_setup_slack":0.10,"worst_hold_slack":0.05,"top_paths":[{"startpoint":"u1/Q","endpoint":"u2/D","check":"setup","slack":0.10,"delay":1.2}]}
    cand={"worst_setup_slack":0.11,"worst_hold_slack":0.045,"top_paths":[{"startpoint":"u1/Q","endpoint":"u2/D","check":"setup","slack":0.11,"delay":1.19}]}
    r=correlate_timing(cand,ref,slack_tolerance_ns=0.02,path_tolerance_ns=0.02)
    assert r['status']=='PASS'
    assert r['summary']['matched_paths']==1
    assert r['summary']['maximum_error_ns'] <= 0.011


def test_timing_correlation_fails_outside_tolerance():
    r=correlate_timing({"worst_setup_slack":-0.2},{"worst_setup_slack":0.1},slack_tolerance_ns=0.02)
    assert r['status']=='FAIL'
    assert r['violations'][0]['metric']=='worst_setup_slack'


def test_timing_correlation_not_comparable():
    assert correlate_timing({"foo":1},{"bar":2})['status']=='NOT_COMPARABLE'
