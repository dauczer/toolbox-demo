from app.core.permissions import Access, effective_access, has_role, set_assignment

ROLES = ("viewer", "editor")
GROUPS = [
    {"id": "sales", "name": "Commercial", "member_ids": ["julie", "karim"]},
    {"id": "board", "name": "Direction", "member_ids": ["karim"]},
]
JULIE = {"id": "julie", "is_superadmin": False}
KARIM = {"id": "karim", "is_superadmin": False}
CLAIRE = {"id": "claire", "is_superadmin": True}
NOBODY = {"id": "nobody", "is_superadmin": False}


def grant(subject_type, subject_id, role, tool_id="reports"):
    return {"subject_type": subject_type, "subject_id": subject_id, "tool_id": tool_id, "role": role}


def access(user, assignments, mode="both"):
    return effective_access(user, "reports", ROLES, GROUPS, assignments, mode)


def test_access_through_group():
    assert access(JULIE, [grant("group", "sales", "viewer")]) == Access("viewer", "group", "Commercial")


def test_access_through_direct_assignment():
    assert access(JULIE, [grant("user", "julie", "editor")]) == Access("editor", "direct")


def test_strongest_role_wins():
    assignments = [grant("group", "sales", "viewer"), grant("group", "board", "editor")]
    assert access(KARIM, assignments) == Access("editor", "group", "Direction")
    assignments = [grant("group", "sales", "editor"), grant("user", "julie", "viewer")]
    assert access(JULIE, assignments).role == "editor"


def test_no_assignment_means_no_access():
    assignments = [grant("group", "sales", "viewer"), grant("user", "julie", "editor", tool_id="collect")]
    assert access(NOBODY, assignments) is None
    assert has_role(None, ROLES) is False


def test_superadmin_gets_strongest_role():
    assert access(CLAIRE, []) == Access("editor", "superadmin")


def test_has_role_respects_order():
    viewer = Access("viewer", "direct")
    assert has_role(viewer, ROLES) and has_role(viewer, ROLES, "viewer")
    assert not has_role(viewer, ROLES, "editor")
    assert has_role(Access("editor", "direct"), ROLES, "viewer")


def test_assignment_mode_filters_sources():
    assignments = [grant("group", "sales", "viewer"), grant("user", "julie", "editor")]
    assert access(JULIE, assignments, mode="groups").role == "viewer"
    assert access(JULIE, assignments, mode="individual") == Access("editor", "direct")
    assert access(KARIM, assignments, mode="individual") is None


def test_set_assignment_replaces_and_removes():
    assignments = [grant("group", "sales", "viewer")]
    set_assignment(assignments, "group", "sales", "reports", "editor")
    assert assignments == [grant("group", "sales", "editor")]
    set_assignment(assignments, "group", "sales", "reports", None)
    assert assignments == []
