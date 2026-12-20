import json
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load_risk_categories() -> List[Dict[str, Any]]:
    with open(DATA_DIR / "risk_categories.json", "r", encoding="utf-8") as handle:
        return json.load(handle)


def split_sentences_with_pages(pages: List[Tuple[int, str]]) -> List[Tuple[int, str]]:
    """Split page-level text into clean sentences while preserving page numbers."""
    sentence_records: List[Tuple[int, str]] = []
    for page_num, page_text in pages:
        cleaned = re.sub(r"\s+", " ", page_text).strip()
        if not cleaned:
            continue
        raw_sentences = re.split(r"(?<=[.!?;])\s+|\s*\n+\s*", cleaned)
        for sentence in raw_sentences:
            normalized = sentence.strip()
            if len(normalized) >= 25:
                sentence_records.append((page_num, normalized))
    return sentence_records


def classify_risks(
    pages: List[Tuple[int, str]],
    threshold: float = 0.28,
) -> List[Dict[str, Any]]:
    """Flag high-risk insurance clauses using local TF-IDF cosine similarity."""
    categories = _load_risk_categories()
    sentences = split_sentences_with_pages(pages)
    if not sentences or not categories:
        return []

    seed_docs: List[str] = []
    for category in categories:
        seed_docs.append(" ".join(category["seed_phrases"]))

    sentence_texts = [text for _, text in sentences]
    vectorizer = TfidfVectorizer(
        stop_words="english",
        ngram_range=(1, 2),
        lowercase=True,
    )
    seed_matrix = vectorizer.fit_transform(seed_docs)
    sentence_matrix = vectorizer.transform(sentence_texts)

    similarity_matrix = cosine_similarity(sentence_matrix, seed_matrix)

    best_per_category: Dict[str, Dict[str, Any]] = {}
    for sent_idx, (page_num, sentence_text) in enumerate(sentences):
        scores = similarity_matrix[sent_idx]
        cat_idx = int(np.argmax(scores))
        score = float(scores[cat_idx])
        if score < threshold:
            continue
        category = categories[cat_idx]
        risk_name = category["risk_name"]
        existing = best_per_category.get(risk_name)
        if existing is None or score > existing["similarity_score"]:
            best_per_category[risk_name] = {
                "risk_name": risk_name,
                "risk_weight": int(category["risk_weight"]),
                "page_number": page_num,
                "extracted_line": sentence_text,
                "similarity_score": round(score, 4),
                "est_past_cases": int(category["est_past_cases"]),
                "common_outcome": category["common_outcome"],
                "landmark_citation": category["landmark_citation"],
                "recommendation": category["recommendation"],
            }

    flagged = sorted(
        best_per_category.values(),
        key=lambda item: (item["risk_weight"], item["similarity_score"]),
        reverse=True,
    )
    return flagged
