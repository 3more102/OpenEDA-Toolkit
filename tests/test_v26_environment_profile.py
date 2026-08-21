from openeda.environment_profile import capture_environment_profile, compare_environment_profiles


def test_profile_is_deterministic_without_tool_versions():
    a=capture_environment_profile(openeda_version='2.6.0',include_tool_versions=False)
    b=capture_environment_profile(openeda_version='2.6.0',include_tool_versions=False)
    assert a['schema']=='openeda-environment-profile-v1'
    assert a['profile_sha256']==b['profile_sha256']
    assert compare_environment_profiles(a,b)['identical'] is True


def test_profile_diff_finds_version_change():
    a=capture_environment_profile(openeda_version='2.5.0',include_tool_versions=False)
    b=capture_environment_profile(openeda_version='2.6.0',include_tool_versions=False)
    d=compare_environment_profiles(a,b)
    assert not d['identical']
    assert any(x['field']=='openeda_version' for x in d['changes'])
