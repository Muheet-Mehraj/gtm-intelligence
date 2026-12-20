"""Local latent semantic analysis embeddings and a content-versioned FAISS index."""
import csv
import hashlib
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import faiss
import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

DATA = Path(__file__).resolve().parents[1] / "data"
SOURCE = DATA / "companies.csv"


def companies(path=SOURCE):
    with path.open(encoding="utf-8", newline="") as stream:
        return [dict(ticker=r["Symbol"], company=r["Security"], industry=r["GICS Sector"],
                     segment=r["GICS Sub-Industry"], headquarters=r["Headquarters Location"],
                     exchange=r["Exchange"]) for r in csv.DictReader(stream)]


def words(text):
    return tuple(re.findall(r"[a-z0-9]+", text.casefold()))


def company_name(text):
    name = re.sub(r"\s*\(Class [A-Z]\)$", "", text)
    return words(re.sub(r"(?i)\s+(inc|corporation|corp|ltd|plc)\.?$", "", name))


class VectorStore:
    def __init__(self, rows, directory):
        self.rows = rows
        with SOURCE.open(encoding="utf-8", newline="") as stream:
            self.issuers = {r["Symbol"]: r["CIK"] for r in csv.DictReader(stream)}
        docs = [" ".join(row.values()) for row in rows]
        self.version = hashlib.sha256(("lsa-v1" + repr(docs)).encode()).hexdigest()
        root = Path(directory) / self.version
        root.mkdir(parents=True, exist_ok=True)
        self.encoder = TfidfVectorizer(stop_words="english", sublinear_tf=True)
        self.matrix = self.encoder.fit_transform(docs)
        self.names = [company_name(row["company"]) for row in rows]
        self.analyze = self.encoder.build_analyzer()
        self.terms = [set(self.analyze(doc)) for doc in docs]
        index = root / "accounts.faiss"
        weights = root / "components.npy"
        if index.exists() and weights.exists():
            self.components = np.load(weights, allow_pickle=False)
            self.index = faiss.read_index(str(index))
        else:
            model = TruncatedSVD(n_components=min(128, len(rows)-1), random_state=42)
            model.fit(self.matrix)
            self.components = model.components_
            vectors = self.embed(self.matrix)
            self.index = faiss.IndexFlatIP(vectors.shape[1])
            self.index.add(vectors)
            with TemporaryDirectory(dir=root) as temp:
                tmp = Path(temp)
                np.save(tmp / weights.name, self.components)
                faiss.write_index(self.index, str(tmp / index.name))
                os.replace(tmp / weights.name, weights)
                os.replace(tmp / index.name, index)

    def embed(self, matrix):
        return np.ascontiguousarray(normalize(matrix @ self.components.T), dtype="float32")

    def search(self, query, k=5, method="hybrid"):
        if not query.strip() or k <= 0:
            return []
        tokens = words(query)
        if method != "semantic":
            ticker = query.strip().lstrip("$").upper()
            exact = [r for r in self.rows if r["ticker"] == ticker]
            if exact:
                return exact[:k]
            for row, name in zip(self.rows, self.names):
                if tokens == name or tokens == words(row["company"]):
                    return [row]
        x = self.encoder.transform([query])
        if not x.nnz:
            return []
        lexical = (self.matrix @ x.T).toarray().ravel()
        if method == "keyword":
            scores = lexical
        else:
            distances, ids = self.index.search(self.embed(x), len(self.rows))
            scores = np.zeros(len(self.rows))
            scores[ids[0]] = distances[0]
            if method == "hybrid":
                scores = 0.7 * lexical + 0.3 * scores
                scores[lexical == 0] = 0
        if method != "semantic":
            # Exact identities inside longer queries outrank generic sector terms.
            phrase = " " + " ".join(tokens) + " "
            identities = []
            requested = set(self.analyze(query)) - {"find", "companies", "company", "show", "search"}
            for i, (row, name) in enumerate(zip(self.rows, self.names)):
                symbol = row["ticker"].lower()
                if (len(symbol) >= 3 and symbol in requested) or (
                        name and len(" ".join(name)) >= 2 and
                        " " + " ".join(name) + " " in phrase):
                    identities.append(i)
            if identities:
                mask = np.ones(len(self.rows), dtype=bool)
                mask[identities] = False
                scores[mask] = 0
            else:
                for i, terms in enumerate(self.terms):
                    if (not requested or len(terms & requested) * 3 < len(requested) * 2
                            or lexical[i] < 0.12):
                        scores[i] = 0
        # Rank share classes first, then keep one listing per SEC issuer.
        seen, results = set(), []
        for i in np.argsort(-scores, kind="stable"):
            if scores[i] <= 0 or len(results) >= k:
                break
            row = self.rows[i]
            issuer = self.issuers.get(row["ticker"]) or row["ticker"]
            if issuer not in seen:
                seen.add(issuer)
                results.append(row)
        return results

    def match_reasons(self, query, row):
        """Use the same tokenizer and stop words as lexical retrieval."""
        if query.strip().lstrip("$").upper() == row["ticker"]:
            return [f"Ticker match · {row['ticker']}"]
        analyze = self.analyze
        terms = set(analyze(query))
        fields = (("company", "Name"), ("ticker", "Ticker"), ("industry", "Sector"),
                  ("segment", "Sub-industry"), ("headquarters", "Headquarters"),
                  ("exchange", "Exchange"))
        reasons = []
        for field, label in fields:
            overlap = terms.intersection(analyze(row[field]))
            if overlap:
                reasons.append(f"{label} match · {', '.join(sorted(overlap))}")
        return reasons
