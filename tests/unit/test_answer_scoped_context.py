from ai_interviewer.evidence_layer.evidence_index import EvidenceIndex, EvidenceRecord
from ai_interviewer.evidence_layer.evidence_retriever import EvidenceRetriever
from ai_interviewer.interview.intelligence_engine import SharedAIIntelligenceEngine


def _repo(name, records):
    index = EvidenceIndex()
    for path, symbol, excerpt in records:
        index.add(EvidenceRecord(
            repo=name, path=path,
            evidence_type="test" if path.startswith("tests/") else "source",
            start_line=1, end_line=8,
            symbol=symbol, symbol_type="method", excerpt=excerpt,
        ))
    return {"retriever": EvidenceRetriever(index)}


def test_answer_terms_only_rerank_question_matches_inside_selected_repository():
    repositories = {
        "selfchat": _repo("selfchat", [
            ("selfchat/store.py", "Store._append", "Append one JSONL note by serializing the entry."),
            ("tests/test_store.py", "StoreTest.test_append", "Test that appending JSONL notes keeps them available."),
            ("selfchat/render.py", "draw_canvas", "Render a game canvas with a raft and obstacles."),
        ]),
        "tlawng-raft": _repo("tlawng-raft", [
            ("src/render.js", "draw", "Draw river, player raft, and obstacles on the canvas."),
        ]),
    }

    wrong_project_answer = SharedAIIntelligenceEngine.retrieve_code_context(
        "How does Store._append write JSONL notes?", repositories,
        repo="selfchat", limit=3, answer="The canvas renders a river and game obstacles.",
        requirements=["append a note to the JSONL file"],
    )
    assert wrong_project_answer
    assert all(item["repo"] == "selfchat" for item in wrong_project_answer)
    assert all(item["path"] != "selfchat/render.py" for item in wrong_project_answer)
    assert all(item["path"] != "src/render.js" for item in wrong_project_answer)
    assert any(item["path"] == "selfchat/store.py" for item in wrong_project_answer)
    assert {item["evidence_kind"] for item in wrong_project_answer} == {"source", "test"}

    relevant_answer = SharedAIIntelligenceEngine.retrieve_code_context(
        "How does Store._append write JSONL notes?", repositories,
        repo="selfchat", limit=3, answer="It appends serialized JSONL records.",
        requirements=["append a note to the JSONL file"],
    )
    target = next(item for item in relevant_answer if item["path"] == "selfchat/store.py")
    assert target["answer_relevance_score"] > 0
    assert target["start_line"] == 1 and target["end_line"] == 8
