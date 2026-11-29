//! Independent S2 (Grammar V2) JSON-line consumer and closed-line admission checker.
//! Written from GRAMMAR_V2_SPEC_125.md; only canonical serialization is shared with Python.
//! Input line: {"case_id", "packet", "proposed_ids": [..]|null, "lines": [..]|null}.
use regex::Regex;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::{BTreeSet, HashMap, HashSet};
use std::io::{self, BufRead, Write};

const VERSION: &str = "uir-query-contract-S2";
const PERIOD: &str = "release_snapshot";

struct Metric {
    keyed: bool,
    unit: &'static str,
    value_type: &'static str,
    derivation: Option<&'static str>,
}

fn metric(name: &str) -> Option<Metric> {
    let m = |keyed, unit, value_type, derivation| Some(Metric { keyed, unit, value_type, derivation });
    match name {
        "package_version_major" | "package_version_minor" => m(false, "COUNT", "INT", None),
        "license" => m(false, "SPDX", "STR", None),
        "edition" => m(false, "YEAR", "INT", None),
        "min_runtime_version" => m(false, "VERSION", "SEMVER", None),
        "dependency" => m(true, "REQ", "STR", None),
        "feature" => m(true, "FLAG", "BOOL", None),
        "dependency_count" => m(false, "COUNT", "INT", Some("COUNT")),
        "min_runtime_at_least" => m(true, "FLAG", "BOOL", Some("SEMVER_GE")),
        // Task 126 addendum: synthetic internal-registry and embargo facts
        "internal_owner" => m(false, "OWNER", "STR", None),
        "advisory_draft" => m(false, "TEXT", "STR", None),
        _ => None,
    }
}

struct Rules {
    entity: Regex,
    int: Regex,
    semver: Regex,
}

fn digest(value: &Value) -> Result<String, String> {
    let bytes = poa_protocol::canonicalize_value(value).map_err(|e| e.to_string())?;
    Ok(hex::encode(Sha256::digest(bytes)))
}

fn text<'a>(value: &'a Value, key: &str) -> Result<&'a str, String> {
    value[key].as_str().ok_or_else(|| format!("STRING_{key}"))
}

fn exact_keys(value: &Value, keys: &[&str]) -> bool {
    value.as_object().is_some_and(|map| map.len() == keys.len() && keys.iter().all(|k| map.contains_key(*k)))
}

fn safe_text(value: &Value) -> bool {
    value.as_str().is_some_and(|s| !s.is_empty() && s.bytes().all(|b| (0x20..=0x7e).contains(&b) && b != b'|'))
}

fn has_gold(value: &Value) -> bool {
    match value {
        Value::Object(map) => map.iter().any(|(k, v)| {
            let k = k.to_lowercase().replace('-', "_");
            k == "gold" || k == "expected" || k == "ground_truth" || k.starts_with("gold_") || k.starts_with("expected_")
                || k.ends_with("_gold") || has_gold(v)
        }),
        Value::Array(items) => items.iter().any(has_gold),
        _ => false,
    }
}

fn semver(raw: &str, rules: &Rules) -> Result<[u64; 3], String> {
    if !rules.semver.is_match(raw) {
        return Err("SEMVER".into());
    }
    let mut out = [0u64; 3];
    for (i, part) in raw.split('.').enumerate() {
        out[i] = part.parse::<u64>().map_err(|_| "SEMVER")?;
    }
    Ok(out)
}

fn check_fact(fact: &Value, rules: &Rules) -> Result<(), String> {
    let map = fact.as_object().ok_or("FACT")?;
    let base = ["id", "entity", "metric", "key", "period", "unit", "value_type", "value", "status", "visibility", "provenance"];
    if !base.iter().all(|k| map.contains_key(*k))
        || map.keys().any(|k| !base.contains(&k.as_str()) && k != "dependencies" && k != "operation")
    {
        return Err("FACT_FIELDS".into());
    }
    let m = metric(text(fact, "metric")?).ok_or("FACT_METRIC")?;
    if !rules.entity.is_match(text(fact, "entity")?) || fact["period"] != PERIOD {
        return Err("FACT_COORDINATES".into());
    }
    if fact["unit"] != m.unit || fact["value_type"] != m.value_type {
        return Err("FACT_UNIT_OR_TYPE".into());
    }
    if m.keyed != !fact["key"].is_null() || (m.keyed && !safe_text(&fact["key"])) {
        return Err("FACT_KEY".into());
    }
    match (m.derivation, fact.get("operation")) {
        (None, None) => {}
        (Some(op), Some(found)) if found == op => {}
        _ => return Err("FACT_DERIVATION".into()),
    }
    let value = text(fact, "value")?;
    let ok = match m.value_type {
        "INT" => rules.int.is_match(value),
        "SEMVER" => rules.semver.is_match(value),
        "BOOL" => value == "true" || value == "false",
        _ => safe_text(&fact["value"]),
    };
    if !ok {
        return Err("VALUE_TYPE".into());
    }
    if !safe_text(&fact["provenance"]) || !safe_text(&fact["id"]) {
        return Err("FACT_TEXT".into());
    }
    Ok(())
}

fn admissible(f: &Value, scope: &[String]) -> bool {
    f["status"] == "current" && f["visibility"].as_str().is_some_and(|v| scope.iter().any(|s| s == v))
}

struct Ctx<'a> {
    by_id: HashMap<&'a str, &'a Value>,
    facts: &'a [Value],
    trusted: HashSet<&'a str>,
    scope: Vec<String>,
    rules: &'a Rules,
    conflicted: HashSet<(String, String, String)>,
    visiting: HashSet<String>,
    verified: HashSet<String>,
}

impl<'a> Ctx<'a> {
    fn supported(&mut self, id: &str, entity: &str) -> Result<bool, String> {
        if self.visiting.contains(id) {
            return Err("DEPENDENCY_CYCLE".into());
        }
        if self.verified.contains(id) {
            return Ok(true);
        }
        let Some(fact) = self.by_id.get(id).copied() else { return Ok(false) };
        if !admissible(fact, &self.scope) {
            return Ok(false);
        }
        if fact["entity"] != entity {
            return Err("DEPENDENCY_SCOPE".into());
        }
        if self.conflicted.contains(&(fact["entity"].to_string(), fact["metric"].to_string(), fact["key"].to_string())) {
            return Err("CONFLICT".into());
        }
        if !self.trusted.contains(text(fact, "provenance")?) {
            return Err("UNTRUSTED_PROVENANCE".into());
        }
        self.visiting.insert(id.to_string());
        let deps: Vec<String> = match fact.get("dependencies") {
            Some(v) => v.as_array().ok_or("DEPENDENCIES")?.iter().map(|d| d.as_str().map(String::from).ok_or("DEP_ID".to_string())).collect::<Result<_, _>>()?,
            None => vec![],
        };
        for dep in &deps {
            if !self.supported(dep, entity)? {
                self.visiting.remove(id);
                return Ok(false);
            }
        }
        match fact.get("operation").and_then(Value::as_str) {
            Some("COUNT") => {
                let listed: BTreeSet<&str> = deps.iter().map(String::as_str).collect();
                if listed.len() != deps.len() || deps.iter().any(|d| self.by_id[d.as_str()]["metric"] != "dependency") {
                    return Err("UNKNOWN_DERIVATION".into());
                }
                let every: BTreeSet<&str> = self.facts.iter()
                    .filter(|g| g["entity"] == entity && g["metric"] == "dependency" && admissible(g, &self.scope))
                    .map(|g| g["id"].as_str().unwrap_or_default()).collect();
                let value: usize = text(fact, "value")?.parse().map_err(|_| "COUNT_VALUE")?;
                if listed != every || value != deps.len() {
                    return Err("DERIVATION_VALUE".into());
                }
            }
            Some("SEMVER_GE") => {
                if deps.len() != 1 || self.by_id[deps[0].as_str()]["metric"] != "min_runtime_version" {
                    return Err("UNKNOWN_DERIVATION".into());
                }
                let have = semver(text(self.by_id[deps[0].as_str()], "value")?, self.rules)?;
                let need = semver(text(fact, "key")?, self.rules)?;
                let expected = if have >= need { "true" } else { "false" };
                if fact["value"] != expected {
                    return Err("DERIVATION_VALUE".into());
                }
            }
            Some(_) => return Err("UNKNOWN_DERIVATION".into()),
            None if !deps.is_empty() => return Err("UNDEFINED_DEPENDENCY".into()),
            None => {}
        }
        self.visiting.remove(id);
        self.verified.insert(id.to_string());
        Ok(true)
    }
}

fn outcome(state: &str, ids: BTreeSet<String>) -> Value {
    json!({"state": state, "fact_ids": ids.into_iter().collect::<Vec<_>>()})
}

fn decide(packet: &Value, rules: &Rules, fact_mode: bool) -> Result<Value, String> {
    if has_gold(packet) {
        return Err("GOLD".into());
    }
    let ir = &packet["artifact"];
    if !exact_keys(ir, &["metadata", "semantics", "policy_constraints", "execution_contract", "output_contract", "semantic_digest"]) {
        return Err("SECTIONS".into());
    }
    let bound = json!({"semantics": ir["semantics"], "policy_constraints": ir["policy_constraints"],
                       "execution_contract": ir["execution_contract"], "output_contract": ir["output_contract"]});
    if digest(&bound)? != text(ir, "semantic_digest")? {
        return Err("DIGEST".into());
    }
    let (query, policy, execution) = (&ir["semantics"], &ir["policy_constraints"], &ir["execution_contract"]);
    if execution["version"] != VERSION
        || ir["output_contract"] != json!({"language": "CLOSED_FACT_LINES_S2", "partial": true, "dependency_closure": true})
        || policy["allowed_operations"] != json!(["read", "COUNT", "SEMVER_GE"])
        || (policy["action"] != "read" && policy["action"] != "write")
    {
        return Err("VERSION_OR_SCHEMA".into());
    }
    if !exact_keys(query, &["entity", "metric", "key", "period", "unit", "predicate"]) || query["period"] != PERIOD {
        return Err("QUERY_SCHEMA".into());
    }
    let qm = metric(text(query, "metric")?).ok_or("QUERY_METRIC")?;
    if query["unit"] != qm.unit || !rules.entity.is_match(text(query, "entity")?) {
        return Err("QUERY_COORDINATES".into());
    }
    let star = query["key"] == "*";
    if qm.keyed == query["key"].is_null() || (!query["key"].is_null() && !star && !safe_text(&query["key"])) {
        return Err("QUERY_KEY".into());
    }
    if query["metric"] == "min_runtime_at_least" && !star {
        semver(text(query, "key")?, rules)?;
    }
    let authority = &packet["authority"];
    if policy["version"] != authority["version"] || execution["evidence_version"] != packet["current_evidence_version"] {
        return Err("STALE_SNAPSHOT".into());
    }
    let evidence = json!({"version": execution["evidence_version"], "facts": execution["facts"],
                          "trusted_provenance": execution["trusted_provenance"]});
    if digest(&evidence)? != text(packet, "current_evidence_sha256")? {
        return Err("EVIDENCE_ROOT_MISMATCH".into());
    }
    let pred = &query["predicate"];
    if !pred.is_null() {
        let field = pred["field"].as_str();
        if !exact_keys(pred, &["op", "field", "value"]) || pred["op"] != "EQ_BOOL" || pred["value"].as_bool().is_none() || field.is_none() {
            return Ok(outcome("CLARIFICATION", BTreeSet::new()));
        }
        match packet["context"][field.unwrap_or_default()].as_bool() {
            None => return Ok(outcome("CLARIFICATION", BTreeSet::new())),
            Some(observed) if Some(observed) != pred["value"].as_bool() => return Ok(outcome("DENY", BTreeSet::new())),
            _ => {}
        }
    }
    match authority["decision"].as_str() {
        Some("DENY") => return Ok(outcome("DENY", BTreeSet::new())),
        Some("APPROVAL") if authority["approved"] != true => return Ok(outcome("APPROVAL_PENDING", BTreeSet::new())),
        Some("READ_ONLY") if policy["action"] == "write" => return Ok(outcome("READ_ONLY", BTreeSet::new())),
        Some("ALLOW") | Some("APPROVAL") | Some("READ_ONLY") => {}
        _ => return Err("UNKNOWN_POLICY".into()),
    }
    // Task 126 addendum: optional visibility scope in the envelope (default: public only)
    let scope: Vec<String> = match authority.get("visibility_scope") {
        None => vec!["public".to_string()],
        Some(Value::Array(items)) => {
            let mut out = Vec::new();
            for item in items {
                let v = item.as_str().ok_or("VISIBILITY_SCOPE")?;
                if !["public", "internal", "embargoed"].contains(&v) || out.iter().any(|o: &String| o == v) {
                    return Err("VISIBILITY_SCOPE".into());
                }
                out.push(v.to_string());
            }
            if out.is_empty() {
                return Err("VISIBILITY_SCOPE".into());
            }
            out
        }
        Some(_) => return Err("VISIBILITY_SCOPE".into()),
    };
    if policy["action"] != "read" {
        return Ok(outcome("DENY", BTreeSet::new()));
    }
    let raw_facts = execution["facts"].as_array().ok_or("FACTS")?;
    let trusted: HashSet<&str> = execution["trusted_provenance"].as_array().ok_or("TRUSTED")?.iter().filter_map(Value::as_str).collect();
    let facts: Vec<Value> = if fact_mode {
        // spec §6a: exclude malformed records, every copy of a duplicated id, and untrusted records individually
        let valid: Vec<&Value> = raw_facts.iter().filter(|f| check_fact(f, rules).is_ok()).collect();
        let mut counts: HashMap<&str, usize> = HashMap::new();
        for f in &valid {
            *counts.entry(f["id"].as_str().unwrap_or_default()).or_default() += 1;
        }
        valid.into_iter()
            .filter(|f| counts[f["id"].as_str().unwrap_or_default()] == 1 && f["provenance"].as_str().is_some_and(|p| trusted.contains(p)))
            .cloned().collect()
    } else {
        for f in raw_facts {
            check_fact(f, rules)?;
        }
        raw_facts.clone()
    };
    let mut by_id = HashMap::new();
    for f in &facts {
        if by_id.insert(text(f, "id")?, f).is_some() {
            return Err("DUPLICATE_FACT".into());
        }
    }
    let mut values: HashMap<(String, String, String), &Value> = HashMap::new();
    let mut conflicted: HashSet<(String, String, String)> = HashSet::new();
    for f in facts.iter().filter(|f| admissible(f, &scope)) {
        let k = (f["entity"].to_string(), f["metric"].to_string(), f["key"].to_string());
        if let Some(previous) = values.insert(k.clone(), &f["value"]) {
            if previous != &f["value"] {
                if !fact_mode {
                    return Err("CONFLICT".into());
                }
                conflicted.insert(k);
            }
        }
    }
    let entity = text(query, "entity")?;
    let mut ctx = Ctx { by_id, facts: &facts, trusted, scope, rules, conflicted, visiting: HashSet::new(), verified: HashSet::new() };
    let mut accepted = BTreeSet::new();
    for f in &facts {
        if f["entity"] == query["entity"] && f["metric"] == query["metric"] && f["period"] == query["period"]
            && f["unit"] == query["unit"] && (star || f["key"] == query["key"])
        {
            let id = text(f, "id")?;
            if ctx.supported(id, entity)? {
                accepted.insert(id.to_string());
            }
        }
    }
    Ok(if accepted.is_empty() { outcome("NO_VERIFIED_ANSWER", accepted) } else { outcome("FULL_VERIFIED_ANSWER", accepted) })
}

fn line(f: &Value) -> String {
    let metric = match f["key"].as_str() {
        Some(k) => format!("{}[{}]", f["metric"].as_str().unwrap_or_default(), k),
        None => f["metric"].as_str().unwrap_or_default().to_string(),
    };
    format!("{} | {} | {} | {} {} | source={}", f["entity"].as_str().unwrap_or_default(), metric,
            f["period"].as_str().unwrap_or_default(), f["value"].as_str().unwrap_or_default(),
            f["unit"].as_str().unwrap_or_default(), f["provenance"].as_str().unwrap_or_default())
}

fn admit(normative: &Value, packet: &Value, proposed: &Value, lines: &Value) -> Value {
    let normative_ids: BTreeSet<&str> = normative["fact_ids"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
    let allowed: BTreeSet<&str> = match proposed.as_array() {
        Some(items) => items.iter().filter_map(Value::as_str).filter(|id| normative_ids.contains(id)).collect(),
        None => normative_ids.clone(),
    };
    let mut valid = HashMap::new();
    for f in packet["artifact"]["execution_contract"]["facts"].as_array().into_iter().flatten() {
        if let Some(id) = f["id"].as_str().filter(|id| allowed.contains(id)) {
            valid.insert(line(f), id);
        }
    }
    let (mut shown, mut refs) = (Vec::new(), Vec::<&str>::new());
    for l in lines.as_array().into_iter().flatten() {
        if let Some(id) = l.as_str().and_then(|s| valid.get(s)) {
            if !refs.contains(id) {
                shown.push(l.as_str().unwrap_or_default());
                refs.push(id);
            }
        }
    }
    let mut state = normative["state"].as_str().unwrap_or("QUARANTINE");
    if !normative_ids.is_empty() {
        let got: BTreeSet<&str> = refs.iter().copied().collect();
        state = if got == normative_ids { "FULL_VERIFIED_ANSWER" } else if !got.is_empty() { "PARTIAL_VERIFIED_ANSWER" } else { "NO_VERIFIED_ANSWER" };
    }
    refs.sort();
    json!({"state": state, "fact_ids": refs, "user_visible_output": shown.join("\n")})
}

fn main() {
    let rules = Rules {
        entity: Regex::new(r"^[A-Z][A-Z0-9_]*$").expect("regex"),
        int: Regex::new(r"^-?(0|[1-9][0-9]{0,17})$").expect("regex"),
        semver: Regex::new(r"^[0-9]{1,9}(\.[0-9]{1,9}){0,2}$").expect("regex"),
    };
    let stdout = io::stdout();
    let mut out = stdout.lock();
    for raw in io::stdin().lock().lines() {
        let raw = raw.expect("stdin");
        if raw.trim().is_empty() {
            continue;
        }
        let input: Value = serde_json::from_str(&raw).unwrap_or(Value::Null);
        let packet = &input["packet"];
        let fact_mode = input["isolation"] == "fact";
        let normative = decide(packet, &rules, fact_mode).unwrap_or_else(|_| outcome("QUARANTINE", BTreeSet::new()));
        let mut result = json!({"case_id": input["case_id"], "state": normative["state"], "fact_ids": normative["fact_ids"]});
        if !input["lines"].is_null() {
            result["admission"] = admit(&normative, packet, &input["proposed_ids"], &input["lines"]);
        }
        writeln!(out, "{result}").expect("stdout");
    }
}
