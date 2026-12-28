from veilindex.retrieve import BM25, Index, chunk


def test_chunks_cover_every_word_with_overlap():
    words = [f"w{i}" for i in range(500)]
    cs = chunk(" ".join(words))
    assert set(" ".join(cs).split()) == set(words) and cs[0].split()[-1] in cs[1].split()
    assert chunk("") == []


def test_bm25_and_index_modes():
    assert BM25(["red apple", "blue car"]).scores("car").argmax() == 1
    ix = Index()
    ix.add_many([("a", "water damage at a pharmacy"), ("b", "tractor loan for a farmer")])
    for mode in ("dense", "bm25", "hybrid"):
        assert ix.search("tractor loan", 2, mode)[0][0] == "b"
    assert Index().search("anything") == []
