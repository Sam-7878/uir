"""T200 / D128-4: NL sentence generator v3 — only the yes/no threshold questions change (the object of the question is explicit).

v2 (Task 126): "Is the MSRV of {p} at least {k}?" / "Does {p} require Python {k} or newer?" — the PyPI wording was read as
"is k enough?" by the models ("no, 3.10 is required"), while the reference flag means "minimum supported version >= k".
v3 states the object: "Is the minimum {runtime} version that {p} supports {k} or higher?". The Task 126 NL set and the Task 127 data are
not changed; v3 is used for new items from Task 129 on. All other templates are taken from stage126/nl_set.py unchanged.
"""
RUNTIME = {"cargo": "Rust", "pypi": "Python"}
V3 = {"en": "Is the minimum {runtime} version that {p} supports {k} or higher?",
      "ko": "{p}의 최소 지원 {runtime} 버전이 {k} 이상인가요?"}


def threshold_question(ecosystem, package, threshold, lang):
    return V3[lang].format(runtime=RUNTIME[ecosystem], p=package, k=threshold)


def sentence(base, lang, rng):
    """v3 sentence for one base query: threshold questions use V3; every other metric delegates to the frozen v2 grammar."""
    q = base["query"]
    if q["metric"] == "min_runtime_at_least":
        return threshold_question(base["ecosystem"], base["package_name"], q["key"], lang)
    from ..stage126.nl_set import grammar_sentence
    return grammar_sentence(base, lang, rng)
