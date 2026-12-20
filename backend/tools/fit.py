"""Campaign fit, not a probability of conversion."""
import csv

import numpy as np
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from backend.memory.vector_store import DATA


def features(row):
    return row["industry"] + " " + row["segment"]


def labeled(rows):
    accounts = {r["ticker"]: r for r in rows}
    with (DATA / "fit.csv").open() as stream:
        labels = list(csv.DictReader(stream))
    assert len({r["ticker"] for r in labels}) == len(labels)
    return [accounts[r["ticker"]] for r in labels], np.array([int(r["fit"]) for r in labels])


def train(rows, y):
    return make_pipeline(CountVectorizer(binary=True), LogisticRegression(
        random_state=42, max_iter=500)).fit([features(r) for r in rows], y)


class Campaign:
    def __init__(self, accounts):
        rows, y = labeled(accounts)
        self.model = train(rows, y)
        vectorizer, classifier = self.model.steps[0][1], self.model.steps[1][1]
        self.vectorizer = vectorizer
        self.names = vectorizer.get_feature_names_out()
        self.mean = np.asarray(vectorizer.transform([features(r) for r in rows]).mean(0)).ravel()
        self.weights = classifier.coef_[0]
        self.base = float(classifier.intercept_[0] + self.mean @ self.weights)

    def explain(self, row):
        # Exact interventional SHAP for the linear logit, with the training set as background.
        x = self.vectorizer.transform([features(row)]).toarray()[0]
        phi = self.weights * (x - self.mean)
        return dict(icp_score=float(self.model.predict_proba([features(row)])[0, 1]),
                    shap_base_logit=self.base, shap_logit=dict(zip(self.names.tolist(), phi.tolist())))
