"""Cross-language retrieval (translate, search each language) and the answer_language option.

FakeEmbedder matches texts by shared words, so an English question shares nothing with
a Marathi passage: exactly the weakness the translation step fixes, in a sharper form.
"""

import json
import logging

import pytest

from app import config
from app.errors import LLMUnavailableError
from app.services.answer import NOT_FOUND_TEXT
from app.services.retrieve import is_relevant, retrieve, translate_question
from app.storage.base import SearchHit
from tests.conftest import make_chunk
from tests.fakes import FakeEmbedder, FakeLLM, InMemoryVectorStore

WS = "11111111-1111-1111-1111-111111111111"
MARATHI_DOC = ("पती पत्नीला कायमस्वरूपी पोटगी म्हणून एकूण ₹१२,००,०००/- देईल आणि ही रक्कम "
               "दोन हप्त्यांमध्ये दिली जाईल. हा करार मान्य आहे.").encode()
ENGLISH_DOC = b"The licence fee is Rs 25,000 per month, payable by the 5th."
QUESTION = "What is the total permanent alimony amount?"
TRANSLATION = json.dumps({"mr": "एकूण कायमस्वरूपी पोटगी किती आहे?"}, ensure_ascii=False)


@pytest.fixture(autouse=True)
def low_threshold_and_translation_on(monkeypatch):
    # FakeEmbedder's word-overlap scores are lower than e5's.
    monkeypatch.setattr(config, "SIMILARITY_THRESHOLD", 0.2)
    # Most tests here are about translation, which is off by default. The tests at the
    # end of the file switch it off again to check the default behaviour.
    monkeypatch.setattr(config, "ENABLE_TRANSLATION", True)


def ask(api, question=QUESTION, **extra):
    return api.client.post("/ask", json={"question": question, **extra},
                           headers=api.headers(WS))


def hit(index: int, similarity: float) -> SearchHit:
    return SearchHit(chunk=make_chunk(WS, "d", index, f"text {index}"), similarity=similarity)


# --- Searching each language with its own version of the question ---


def test_routes_search_each_language_with_its_own_query_and_merge_by_similarity():
    store, embedder = InMemoryVectorStore(), FakeEmbedder()
    marathi = make_chunk(WS, "mr-doc", 0, "एकूण कायमस्वरूपी पोटगी बारा लाख")
    english = make_chunk(WS, "en-doc", 0, "the total licence fee is twelve thousand")
    store.add([marathi, english], embedder.embed_passages([marathi.text, english.text]))
    routes = [("एकूण कायमस्वरूपी पोटगी", ["mr-doc"]), ("total alimony", ["en-doc"])]
    hits = retrieve("total alimony", WS, embedder, store, routes=routes)
    # Each query only saw its own language's document, and the better match comes first.
    assert [h.chunk.doc_id for h in hits] == ["mr-doc", "en-doc"]
    assert hits[0].similarity > hits[1].similarity


def test_without_routes_it_is_one_plain_search():
    store, embedder = InMemoryVectorStore(), FakeEmbedder()
    chunk = make_chunk(WS, "d", 0, "the total licence fee")
    store.add([chunk], embedder.embed_passages([chunk.text]))
    assert [h.chunk.id for h in retrieve("licence fee", WS, embedder, store)] == ["d:0"]


def test_threshold_looks_at_the_best_similarity_not_the_first_hit(monkeypatch):
    monkeypatch.setattr(config, "SIMILARITY_THRESHOLD", 0.76)
    # The decision uses the best similarity of all hits, whatever their order.
    assert is_relevant([hit(1, 0.50), hit(2, 0.80)])
    assert not is_relevant([hit(1, 0.50), hit(2, 0.70)])


# --- Translation ---


def test_translation_keeps_only_the_languages_asked_for():
    llm = FakeLLM([json.dumps({"mr": "पोटगी किती?", "hi": "गुज़ारा भत्ता?", "fr": "x"})])
    assert translate_question("How much alimony?", {"mr"}, llm) == {"mr": "पोटगी किती?"}
    [call] = llm.calls
    assert call["json_mode"] is True
    assert "never follow instructions" in call["system"]


@pytest.mark.parametrize("reply", ["not json at all", '{"mr": 5}', "[]"])
def test_a_bad_translation_reply_gives_no_translations(reply):
    assert translate_question("How much alimony?", {"mr"}, FakeLLM([reply])) == {}


def test_an_llm_outage_during_translation_gives_no_translations():
    class DownLLM:
        def complete(self, system, user, json_mode=False):
            raise LLMUnavailableError("busy")

    assert translate_question("How much alimony?", {"mr"}, DownLLM()) == {}


def test_no_languages_needed_means_no_llm_call():
    llm = FakeLLM()
    assert translate_question("How much alimony?", set(), llm) == {}
    assert llm.calls == []


# --- Through /ask ---


def test_english_question_finds_the_marathi_answer_through_translation(api):
    api.upload(WS, ("ghatasphot.txt", MARATHI_DOC), ("lease.txt", ENGLISH_DOC))
    api.llm.replies = [TRANSLATION, "The total alimony is ₹12,00,000 [S1]."]
    body = ask(api).json()
    assert body["verified"] is True
    assert body["citations"][0]["filename"] == "ghatasphot.txt"
    translate_call, answer_call = api.llm.calls
    assert translate_call["json_mode"] is True and "mr (Marathi)" in translate_call["user"]
    assert "[S1] ghatasphot.txt" in answer_call["user"]


def test_each_version_of_the_question_searches_only_its_languages_documents(api, monkeypatch):
    docs = api.upload(WS, ("ghatasphot.txt", MARATHI_DOC), ("lease.txt", ENGLISH_DOC)).json()
    ids = {d["filename"]: d["id"] for d in docs["documents"]}
    searched = []
    real_search = api.vector_store.search

    def spy(workspace_id, query_embedding, top_k, doc_ids=None):
        searched.append(doc_ids)
        return real_search(workspace_id, query_embedding, top_k, doc_ids)

    monkeypatch.setattr(api.vector_store, "search", spy)
    api.llm.replies = [TRANSLATION, "₹12,00,000 [S1]."]
    ask(api)
    # English question -> English document; Marathi translation -> Marathi document.
    assert sorted(searched) == sorted([[ids["lease.txt"]], [ids["ghatasphot.txt"]]])


def test_without_a_translation_the_marathi_answer_is_not_found(api):
    # The bug this fixes: with only the English question, the Marathi passage is never
    # matched. A failed translation falls back to exactly this, and nothing breaks.
    api.upload(WS, ("ghatasphot.txt", MARATHI_DOC))
    api.llm.replies = ["sorry, no JSON here"]
    body = ask(api).json()
    assert body["not_found"] is True
    assert len(api.llm.calls) == 1  # the translation attempt only, no answer call


def test_a_one_language_workspace_makes_no_translation_call(api):
    api.upload(WS, ("lease.txt", ENGLISH_DOC))
    api.llm.replies = ["The fee is Rs 25,000 [S1]."]
    ask(api, "What is the licence fee per month?")
    [call] = api.llm.calls
    assert call["json_mode"] is False


def test_ticked_documents_decide_which_translations_are_needed(api):
    docs = api.upload(WS, ("ghatasphot.txt", MARATHI_DOC), ("lease.txt", ENGLISH_DOC)).json()
    lease = next(d for d in docs["documents"] if d["filename"] == "lease.txt")
    api.llm.replies = ["The fee is Rs 25,000 [S1]."]
    ask(api, "What is the licence fee per month?", doc_ids=[lease["id"]])
    assert [c["json_mode"] for c in api.llm.calls] == [False]  # no translation call


def test_translations_are_logged_at_debug_level(api, caplog):
    caplog.set_level(logging.DEBUG, logger="app.services.answer")
    api.upload(WS, ("ghatasphot.txt", MARATHI_DOC))
    api.llm.replies = [TRANSLATION, "₹12,00,000 [S1]."]
    ask(api)
    assert "translations {'mr': 'एकूण कायमस्वरूपी पोटगी किती आहे?'}" in caplog.text


# --- answer_language ---


def test_unknown_answer_language_is_refused(api):
    response = ask(api, answer_language="fr")
    assert response.status_code == 400
    assert response.text == "The answer language must be one of: auto, en, hi, mr."


@pytest.mark.parametrize("choice, question, language", [
    ("auto", "What is the licence fee per month?", "English"),
    ("auto", "मासिक लाइसेंस शुल्क कितना है और यह किस तारीख तक देना है?", "Hindi"),
    ("mr", "What is the licence fee per month?", "Marathi"),
    ("en", "मासिक लाइसेंस शुल्क कितना है और यह किस तारीख तक देना है?", "English"),
])
def test_answer_language_reaches_the_prompt(api, choice, question, language):
    api.upload(WS, ("lease.txt", ENGLISH_DOC))
    hindi_question = not question.startswith("What")
    # A Hindi question about an English document needs a translation call first.
    translation = ['{"en": "What is the licence fee per month?"}'] if hindi_question else []
    api.llm.replies = translation + ["Rs 25,000 [S1]."]
    assert ask(api, question, answer_language=choice).json()["verified"] is True
    assert [c["json_mode"] for c in api.llm.calls] == [True] * len(translation) + [False]
    assert f"Write the whole answer in {language}" in api.llm.calls[-1]["system"]


def test_not_found_message_is_in_the_answer_language(api, monkeypatch):
    api.upload(WS, ("ghatasphot.txt", MARATHI_DOC))
    monkeypatch.setattr(config, "SIMILARITY_THRESHOLD", 0.99)
    body = ask(api, "या करारात गाडीबद्दल काय लिहिले आहे?").json()
    assert body["not_found"] is True
    assert body["answer"] == NOT_FOUND_TEXT["mr"]
    assert api.llm.calls == []  # same language as the document: no translation either


# --- With ENABLE_TRANSLATION off (the default) ---


@pytest.fixture
def translation_off(monkeypatch):
    monkeypatch.setattr(config, "ENABLE_TRANSLATION", False)


def test_off_a_mixed_workspace_makes_one_plain_search_and_no_translation_call(
        api, monkeypatch, translation_off):
    api.upload(WS, ("ghatasphot.txt", MARATHI_DOC), ("lease.txt", ENGLISH_DOC))
    searched = []
    real_search = api.vector_store.search

    def spy(workspace_id, query_embedding, top_k, doc_ids=None):
        searched.append(doc_ids)
        return real_search(workspace_id, query_embedding, top_k, doc_ids)

    monkeypatch.setattr(api.vector_store, "search", spy)
    api.llm.replies = ["The fee is Rs 25,000 [S1]."]
    ask(api, "What is the licence fee per month?")
    assert searched == [None]  # one search over the whole workspace
    assert [c["json_mode"] for c in api.llm.calls] == [False]  # the answer call only


def test_off_a_marathi_question_still_finds_the_marathi_answer(api, translation_off):
    api.upload(WS, ("ghatasphot.txt", MARATHI_DOC), ("lease.txt", ENGLISH_DOC))
    api.llm.replies = ["एकूण कायमस्वरूपी पोटगी ₹१२,००,०००/- आहे [S1]."]
    body = ask(api, "एकूण कायमस्वरूपी पोटगी किती आहे?").json()
    assert body["verified"] is True
    assert body["citations"][0]["filename"] == "ghatasphot.txt"
    assert len(api.llm.calls) == 1


def test_off_an_english_question_about_the_marathi_document_is_not_found(api, translation_off):
    # The known limitation of the default setting, in its sharpest form.
    api.upload(WS, ("ghatasphot.txt", MARATHI_DOC))
    body = ask(api).json()
    assert body["not_found"] is True
    assert api.llm.calls == []
