import store

NOW = 1_000_000.0
LATER = NOW + 600


def test_first_use_is_accepted_second_is_rejected():
    assert store.check_and_mark("a", LATER, now=NOW) is True
    assert store.check_and_mark("a", LATER, now=NOW) is False


def test_different_jtis_are_independent():
    assert store.check_and_mark("a", LATER, now=NOW) is True
    assert store.check_and_mark("b", LATER, now=NOW) is True


def test_purge_removes_only_expired():
    store.check_and_mark("old", NOW + 10, now=NOW)
    store.check_and_mark("new", NOW + 100, now=NOW)

    assert store.purge_expired(now=NOW + 50) == 1
    # "new" is still remembered, "old" has been forgotten
    assert store.check_and_mark("new", NOW + 100, now=NOW + 50) is False
    assert store.check_and_mark("old", NOW + 200, now=NOW + 50) is True


def test_check_and_mark_purges_on_the_fly():
    store.check_and_mark("a", NOW + 10, now=NOW)
    # once its exp has passed, the jti is forgotten during the next call
    store.check_and_mark("b", NOW + 100, now=NOW + 20)
    assert store.purge_expired(now=NOW + 20) == 0


def test_clear_forgets_everything():
    store.check_and_mark("a", LATER, now=NOW)
    store.clear()
    assert store.check_and_mark("a", LATER, now=NOW) is True
