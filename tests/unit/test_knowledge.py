from blackforge.core.knowledge import KnowledgeBase


def test_hybrid_search_ranks_exact(store):
    kb = KnowledgeBase(store)
    kb.add("finding", "UPX packed binary", "upx0 upx1 section names")
    kb.add("finding", "PDF javascript", "openaction launch")
    hits = kb.search("UPX packed")
    assert hits and "UPX" in hits[0]["title"]