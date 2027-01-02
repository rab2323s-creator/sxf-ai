#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Reproduce the SXF citation-quality secondary analysis using Python 3.12+."""
import argparse
from collections import Counter, defaultdict
import csv
from functools import cache
import hashlib
from itertools import combinations
import json
from pathlib import Path
import random
from statistics import correlation, mean, median
from urllib.parse import urldefrag, urlsplit, urlunsplit
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
TOOLS = ('google-ai-mode', 'chatgpt-search')
SEED = 20270102
RESAMPLES = 10_000
EARLY_STATUSES = {'source_retrieved', 'dated_evidence_retrieved'}
LEDGER_STATUSES = EARLY_STATUSES | {'search_evidence_retrieved'}


def csv_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as file:
        return list(csv.DictReader(file))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def average(values):
    values = [value for value in values if value is not None]
    return mean(values) if values else None


@cache
def host(url):
    name = urlsplit(url).hostname or ''
    return name.rstrip('.').removeprefix('www.')


@cache
def document(url):
    parts = urlsplit(urldefrag(url).url)
    return urlunsplit((parts.scheme, host(url), parts.path, parts.query, ''))


class PublicSuffixes:
    """Snapshot of ICANN and PRIVATE rules, including wildcards and exceptions."""

    def __init__(self, path):
        self.rules = set()
        for line in path.read_text(encoding='utf-8').splitlines():
            if line and not line.startswith('//'):
                self.rules.add(line.encode('idna').decode('ascii'))

    @cache
    def domain(self, hostname):
        labels = hostname.encode('idna').decode('ascii').split('.')
        suffix = 1
        for offset in range(len(labels)):
            tail = '.'.join(labels[offset:])
            if '!' + tail in self.rules:
                suffix = len(labels) - offset - 1
                break
            if tail in self.rules or '*.' + '.'.join(labels[offset+1:]) in self.rules:
                suffix = max(suffix, len(labels) - offset)
        return '.'.join(labels[-(suffix + 1):])


def inputs(benchmark, quality):
    with ZipFile(benchmark / 'response-corpus.zip') as archive:
        records = [json.loads(line) for line in archive.read('responses.jsonl').splitlines()]
    prompts = {row['id']: row for row in csv_rows(benchmark / 'prompts.csv')}
    scores = {row['question_id']: row for row in csv_rows(quality / 'question-scores.csv')}
    ledger = {row['question_id']: row for row in csv_rows(benchmark / 'reference-ledger.csv')}
    captures = {row['slot']: row for row in csv_rows(benchmark / 'capture-metadata.csv')}
    exceptions = {row['slot']: row for row in csv_rows(benchmark / 'acquisition-exceptions.csv')}
    require(len(prompts) == 100 and set(prompts) == set(scores) == set(ledger), 'Prompt join failed')
    require(len(records) == len(captures) == 600, 'Expected 600 scheduled records')
    require({row['slot'] for row in records if row['flags']} == set(exceptions), 'Exception ledger mismatch')
    require(len(exceptions) == 4, 'Expected four acquisition exceptions')
    references = {}
    for qid, row in ledger.items():
        retrieved = json.loads(row['retrieved_source_records'])
        expected = [url.strip() for url in row['draft_reference_urls'].split(' ; ')]
        expected.extend(item['url'] for item in retrieved if item['status'] in LEDGER_STATUSES)
        references[qid] = (
            {host(url) for url in expected if url},
            {document(item['url']) for item in retrieved if item['status'] in EARLY_STATUSES},
        )
    suffixes = PublicSuffixes(ROOT / 'public-suffix-list.dat')
    operators = {row['domain']: row for row in csv_rows(ROOT / 'source-operator-codebook.csv')}
    slots = {}
    for row in records:
        qid = row['question_id']
        key = (qid, row['round'], row['tool'])
        require(key not in slots and row['slot'] in captures, 'Unexpected or duplicate slot')
        require(row['category'] == prompts[qid]['category'] == scores[qid]['category'], 'Category join failed')
        answer = row['answer_text']
        if answer is not None:
            require(hashlib.sha256(answer.encode()).hexdigest() == row['public_text_sha256'],
                    f"Public response digest differs for {row['slot']}")
        urls = set(row['candidate_urls'])
        require(len(urls) == len(row['candidate_urls']) and all(map(host, urls)), 'Invalid candidate list')
        documents = {document(url) for url in urls}
        hosts = {host(url) for url in urls}
        domains = {suffixes.domain(name) for name in hosts}
        expected_hosts, expected_docs = references[qid]
        require(bool(hosts & expected_hosts) == row['source_reference_host_match'],
                f"Reference-host flag differs for {row['slot']}")
        slots[key] = dict(row, urls=urls, documents=documents, hosts=hosts, domains=domains,
                          reference_host=bool(hosts & expected_hosts),
                          reference_document=bool(documents & expected_docs),
                          has_retrieved_reference=bool(expected_docs))
    require(len(slots) == 600 and set(slots) == {
        (qid, rnd, tool) for qid in prompts for rnd in range(1, 4) for tool in TOOLS
    }, 'Schedule mismatch')
    return slots, prompts, scores, exceptions, suffixes, operators


def operator_for(domain, operators):
    if domain in operators:
        row = operators[domain]
        return row['operator_type'], row['identity_evidence_url']
    if domain.endswith(('.gov', '.mil', '.gov.uk', '.gov.au', '.govt.nz', '.gc.ca')):
        return 'governmental', 'Restricted government namespace'
    return 'unclassified', ''


def domain_rows(tool, records, suffixes, operators):
    links, answers = Counter(), Counter()
    unique, prompts, hosts = defaultdict(set), defaultdict(set), defaultdict(set)
    for row in records:
        answers.update(row['domains'])
        for url in row['urls']:
            name = host(url)
            domain = suffixes.domain(name)
            links[domain] += 1
            unique[domain].add(url)
            prompts[domain].add(row['question_id'])
            hosts[domain].add(name)
    total = sum(links.values())
    result = []
    for domain in sorted(links, key=lambda x: (-links[x], x)):
        operator, evidence = operator_for(domain, operators)
        result.append(dict(engine=tool, domain=domain, operator_type=operator,
                           identity_evidence=evidence, url_occurrences=links[domain],
                           share_of_url_occurrences=links[domain]/total,
                           unique_urls=len(unique[domain]), answers_with_domain=answers[domain],
                           prompts_with_domain=len(prompts[domain]), unique_hosts=len(hosts[domain])))
    return result


def group_by_prompt(records):
    groups = defaultdict(list)
    for row in records:
        groups[row['question_id']].append(row)
    return groups


def summarize(records, domains):
    urls = Counter(url for row in records for url in row['urls'])
    counts = [len(row['urls']) for row in records]
    total = sum(counts)
    qgroups = group_by_prompt(records)
    expected = [row for row in records if row['question_id'] != 'Q051']
    retrievable = [row for row in records if row['has_retrieved_reference']]
    distribution = Counter()
    for row in domains:
        distribution[row['operator_type']] += row['url_occurrences']
    return {
        'answers': len(records), 'questions': len(qgroups),
        'url_occurrences': total, 'unique_urls': len(urls),
        'shared_across_captures_occurrences': total-len(urls),
        'singleton_urls': sum(n == 1 for n in urls.values()),
        'unique_documents': len(set().union(*(row['documents'] for row in records))),
        'unique_hosts': len(set().union(*(row['hosts'] for row in records))),
        'unique_domains': len(domains), 'mean_urls': mean(counts), 'median_urls': median(counts),
        'mean_domains': mean(len(row['domains']) for row in records),
        'zero_url_answers': sum(n == 0 for n in counts),
        'zero_url_questions': [qid for qid, rows in sorted(qgroups.items()) if not any(row['urls'] for row in rows)],
        'reference_host_hits': sum(row['reference_host'] for row in expected),
        'reference_host_n': len(expected),
        'reference_document_hits': sum(row['reference_document'] for row in retrievable),
        'reference_document_n': len(retrievable),
        'top_domain_share': domains[0]['share_of_url_occurrences'],
        'top_5_domain_share': sum(row['share_of_url_occurrences'] for row in domains[:5]),
        'domain_hhi': sum(row['share_of_url_occurrences']**2 for row in domains),
        'operator_occurrences': dict(sorted(distribution.items())),
    }


def jaccard(left, right):
    union = left | right
    return len(left & right)/len(union) if union else None


def overlap(left, right, field):
    values = [jaccard(a[field], b[field]) for a, b in zip(left, right, strict=True)]
    return average(values)


def matched_slots(slots, prompts, excluded, strict=False):
    for qid in sorted(set(prompts) - excluded):
        for rnd in range(1, 4):
            pair = tuple(slots[qid, rnd, tool] for tool in TOOLS)
            if all(row['status'] == 'direct_capture' and (not strict or not row['flags']) for row in pair):
                yield pair


def quality_values(scores, qid):
    row = scores[qid]
    return float(row['google_mean']), float(row['chatgpt_mean'])


def question_row(qid, prompt, records, score):
    google, chatgpt = records
    row = dict(question_id=qid, category=prompt['category'], prompt=prompt['prompt'],
               google_paired_rounds='/'.join(str(r['round']) for r in google),
               chatgpt_paired_rounds='/'.join(str(r['round']) for r in chatgpt))
    for label, rows in zip(('google', 'chatgpt'), records):
        row.update({
            f'{label}_mean_urls': mean(len(record['urls']) for record in rows),
            f'{label}_mean_domains': mean(len(record['domains']) for record in rows),
            f'{label}_zero_url_rounds': sum(not record['urls'] for record in rows),
            f'{label}_reference_host_rounds': (
                sum(record['reference_host'] for record in rows) if qid != 'Q051' else None),
            f'{label}_reference_document_rounds': (
                sum(record['reference_document'] for record in rows)
                if rows[0]['has_retrieved_reference'] else None),
            f'{label}_reported_composite_mean': float(score[f'{label}_mean']),
            f'{label}_reported_ratings': int(score[f'{label}_n']),
        })
    for name in ('urls', 'documents', 'hosts', 'domains'):
        row[f'cross_engine_{name}_jaccard'] = overlap(google, chatgpt, name)
    row['rounds_with_shared_url'] = sum(bool(a['urls'] & b['urls']) for a, b in zip(google, chatgpt, strict=True))
    row['rounds_with_shared_domain'] = sum(bool(a['domains'] & b['domains']) for a, b in zip(google, chatgpt, strict=True))
    return row


def stability_rows(groups):
    rows = []
    for tool, prompts in groups.items():
        for qid, captures in sorted(prompts.items()):
            if len(captures) != 3:
                continue
            row = dict(engine=tool, question_id=qid, category=captures[0]['category'])
            for field in ('urls', 'documents', 'hosts', 'domains'):
                sets = [capture[field] for capture in captures]
                similarities = [jaccard(a, b) for a, b in combinations(sets, 2)]
                row.update({
                    f'{field}_jaccard_r1_r2': similarities[0],
                    f'{field}_jaccard_r1_r3': similarities[1],
                    f'{field}_jaccard_r2_r3': similarities[2],
                    f'{field}_mean_jaccard': average(similarities),
                    f'{field}_identical_nonempty': int(bool(sets[0]) and sets[0] == sets[1] == sets[2]),
                    f'{field}_present_all_rounds': len(set.intersection(*sets)),
                    f'{field}_ever_seen': len(set.union(*sets)),
                })
            rows.append(row)
    return rows


def summarize_stability(rows):
    results = {}
    for tool in TOOLS:
        subset = [row for row in rows if row['engine'] == tool]
        results[tool] = {'questions': len(subset)}
        for field in ('urls', 'documents', 'hosts', 'domains'):
            scores = [row[f'{field}_jaccard_{pair}'] for row in subset for pair in ('r1_r2', 'r1_r3', 'r2_r3')]
            defined = [x for x in scores if x is not None]
            results[tool][field] = {
                'mean_jaccard': mean(defined), 'defined_pairs': len(defined),
                'both_empty': len(scores)-len(defined),
                'prompt_mean_jaccard': average(row[f'{field}_mean_jaccard'] for row in subset),
                'identical_nonempty': sum(row[f'{field}_identical_nonempty'] for row in subset),
            }
    return results


def interval(samples):
    ordered = sorted(samples)
    if not ordered:
        return None, None
    return ordered[int(.025*len(ordered))], ordered[int(.975*len(ordered))-1]


def paired_mean(values):
    values = list(values)
    rng = random.Random(SEED)
    distribution = [sum(rng.choices(values, k=len(values)))/len(values) for _ in range(RESAMPLES)]
    lo, hi = interval(distribution)
    return dict(n=len(values), estimate=mean(values), lower_95=lo, upper_95=hi)


def paired_stability(rows):
    by_tool = {tool: {r['question_id']: r for r in rows if r['engine'] == tool} for tool in TOOLS}
    left, right = (by_tool[tool] for tool in TOOLS)
    common = sorted(left.keys() & right.keys())
    output = {}
    for field in ('urls', 'documents', 'hosts', 'domains'):
        metric = f'{field}_mean_jaccard'
        pairs = [(left[q][metric], right[q][metric]) for q in common]
        output[field] = paired_mean(a - b for a,b in pairs if a is not None and b is not None)
    return output


def corr(x, y, method):
    if len(set(x)) < 2 or len(set(y)) < 2:
        return None
    return max(-1, min(1, correlation(x, y, method=method)))


def correlations(cohort, values):
    """Resample the same prompt indices for both engines and their paired contrast."""
    rng = random.Random(SEED)
    samples = [rng.choices(range(len(values)), k=len(values)) for _ in range(RESAMPLES)]
    cols = list(zip(*values, strict=True))
    series = {
        TOOLS[0]: (cols[0], cols[1]),
        TOOLS[1]: (cols[2], cols[3]),
        'paired-google-minus-chatgpt': (tuple(a-b for a,b in zip(cols[0],cols[2])),
                                       tuple(a-b for a,b in zip(cols[1],cols[3]))),
    }
    output = []
    for label, (x, y) in series.items():
        boot = {'linear': [], 'ranked': []}
        for indices in samples:
            sx, sy = [x[i] for i in indices], [y[i] for i in indices]
            for method in boot:
                estimate = corr(sx, sy, method)
                if estimate is not None:
                    boot[method].append(estimate)
        for method, name in (('linear', 'pearson'), ('ranked', 'spearman')):
            lo, hi = interval(boot[method])
            output.append(dict(cohort=cohort, comparison=label, statistic=name,
                               questions=len(values), coefficient=corr(x, y, method),
                               lower_95=lo, upper_95=hi, defined_bootstrap=len(boot[method])))
    return output


def correlation_input(groups, scores):
    for qid in sorted(set(groups[TOOLS[0]]) & set(groups[TOOLS[1]])):
        google, chatgpt = [groups[tool][qid] for tool in TOOLS]
        g, c = quality_values(scores, qid)
        yield mean(len(row['urls']) for row in google), g, mean(len(row['urls']) for row in chatgpt), c


def pair_summary(pairs, scores):
    groups = defaultdict(list)
    for left, right in pairs:
        groups[left['question_id']].append((left, right))
    ordinary = [(left, right) for left, right in pairs if left['question_id'] != 'Q051']
    available_docs = [(left, right) for left, right in pairs if left['has_retrieved_reference']]
    deltas = {
        'mean_urls': [mean(len(a['urls'])-len(b['urls']) for a,b in p) for p in groups.values()],
        'mean_domains': [mean(len(a['domains'])-len(b['domains']) for a,b in p) for p in groups.values()],
        'reference_host_rate': [
            mean(int(a['reference_host'])-int(b['reference_host']) for a,b in p)
            for qid,p in groups.items() if qid != 'Q051'],
        'reference_document_rate': [
            mean(int(a['reference_document'])-int(b['reference_document']) for a,b in p)
            for p in groups.values() if p[0][0]['has_retrieved_reference']],
        'reported_composite_mean': [g-c for g,c in (quality_values(scores, qid) for qid in groups)],
    }
    between = {}
    for field in ('urls', 'documents', 'hosts', 'domains'):
        vals = [jaccard(a[field], b[field]) for a,b in pairs]
        between[field] = {
            'any_intersection': sum(value is not None and value > 0 for value in vals),
            'defined': sum(value is not None for value in vals),
            'both_empty': sum(value is None for value in vals),
            'mean_jaccard': average(vals),
        }
    return dict(pairs=len(pairs), questions=len(groups),
                reference_host_pairs=len(ordinary), reference_document_pairs=len(available_docs),
                same_round_overlap=between, paired_google_minus_chatgpt={k:paired_mean(v) for k,v in deltas.items()})


def role_summary(groups):
    evidence = defaultdict(dict)
    for row in csv_rows(ROOT / 'source-role-evidence.csv'):
        evidence[row['question_id']][document(row['candidate_document_url'])] = row['role']
    observed = defaultdict(set)
    result = {}
    for tool, prompts in groups.items():
        counts = defaultdict(Counter)
        for qid, annotations in evidence.items():
            for record in prompts[qid]:
                counts[qid]['answers'] += 1
                roles = Counter()
                for url in record['urls']:
                    key = document(url)
                    roles[annotations.get(key, 'unclassified')] += 1
                    observed[qid].add(key)
                for role in ('primary', 'secondary', 'unclassified'):
                    counts[qid][f'{role}_url_occurrences'] += roles[role]
                    counts[qid][f'answers_with_{role}'] += bool(roles[role])
        by_prompt = dict(sorted((q, dict(c)) for q,c in counts.items()))
        result[tool] = {
            'by_prompt': by_prompt,
            'totals': dict(Counter({key: sum(c[key] for c in counts.values())
                                    for key in next(iter(counts.values()))})),
        }
    for qid, annotations in evidence.items():
        require(set(annotations) <= observed[qid], f'{qid}: A role annotation lacks a matched candidate URL: {set(annotations)-observed[qid]}')
    return result


def missing_sensitivity(slots, pairs, prompts):
    keys = {(a['question_id'], a['round']) for a,b in pairs}
    scenarios = {}
    for tool in TOOLS:
        records = [slots[qid, rnd, tool] for qid in sorted(prompts) for rnd in range(1, 4)]
        kept = [row for row in records if (row['question_id'], row['round']) in keys]
        maximum = max(len(row['urls']) for row in kept)
        total = sum(len(row['urls']) for row in kept)
        scenarios[tool] = dict(scheduled=len(records), excluded=len(records)-len(kept),
                               assumed_upper_cap=maximum,
                               lower_mean_urls=total/len(records),
                               upper_mean_urls=(total+(len(records)-len(kept))*maximum)/len(records))
    return scenarios


def analyze(benchmark, quality):
    slots, prompts, scores, exceptions, suffixes, operators = inputs(benchmark, quality)
    exception_qs = {slot.split('-')[0] for slot in exceptions}
    primary_exclusions = {row['question_id'] for row in slots.values() if row['status'] != 'direct_capture'}
    cohorts = {
        'primary_matched': list(matched_slots(slots,prompts,set())),
        'strict_matched': list(matched_slots(slots,prompts,set(),strict=True)),
        'primary_clean_questions': list(matched_slots(slots,prompts,primary_exclusions | {'Q051'})),
        'strict_clean_questions': list(matched_slots(slots,prompts,exception_qs | {'Q051'},strict=True)),
    }
    summaries = {}
    correlation_rows = []
    for name, pairs in cohorts.items():
        groups = {tool: group_by_prompt(pair[i] for pair in pairs) for i,tool in enumerate(TOOLS)}
        summary = pair_summary(pairs,scores)
        summary['engines'] = {}
        for i,tool in enumerate(TOOLS):
            records = [pair[i] for pair in pairs]
            domains = domain_rows(tool, records, suffixes, operators)
            summary['engines'][tool] = summarize(records, domains)
        stability = stability_rows(groups)
        summary['stability'] = summarize_stability(stability)
        summary['paired_stability_google_minus_chatgpt'] = paired_stability(stability)
        summaries[name] = summary
        correlation_rows.extend(correlations(name,list(correlation_input(groups,scores))))
    available = {tool: group_by_prompt(
        row for key,row in sorted(slots.items()) if key[2] == tool and row['answer_text'] is not None
    ) for tool in TOOLS}
    correlation_rows.extend(correlations('answer_like_available',list(correlation_input(available,scores))))

    pairs = cohorts['primary_matched']
    groups = {tool: group_by_prompt(pair[i] for pair in pairs) for i,tool in enumerate(TOOLS)}
    question_data = [question_row(qid, prompts[qid], [groups[t][qid] for t in TOOLS], scores[qid])
                     for qid in sorted(prompts)]
    records_by_tool = {tool: [pair[i] for pair in pairs] for i,tool in enumerate(TOOLS)}
    domains = [row for tool, records in records_by_tool.items()
               for row in domain_rows(tool,records,suffixes,operators)]
    category_data = []
    for category in sorted({p['category'] for p in prompts.values()}):
        category_pairs = [pair for pair in pairs if pair[0]['category'] == category]
        qs = sorted(q for q,r in prompts.items() if r['category'] == category)
        for i, tool in enumerate(TOOLS):
            records = [pair[i] for pair in category_pairs]
            row = summarize(records,domain_rows(tool,records,suffixes,operators))
            for key in ('operator_occurrences','zero_url_questions'):
                row[key] = json.dumps(row[key], sort_keys=True, separators=(',', ':'))
            label = 'google' if i == 0 else 'chatgpt'
            category_data.append(dict(category=category, engine=tool,
                                      composite_mean=mean(float(scores[q][f'{label}_mean']) for q in qs),
                                      cross_engine_url_jaccard=overlap(*zip(*category_pairs), 'urls'),
                                      cross_engine_domain_jaccard=overlap(*zip(*category_pairs), 'domains'),
                                      **row))
    stable = stability_rows(groups)
    available_counts = {tool: sum(map(len, by_q.values())) for tool,by_q in available.items()}
    assessed = {}
    for tool,label in zip(TOOLS,('google','chatgpt')):
        totals = [(float(row[f'{label}_mean']),int(row[f'{label}_n'])) for row in scores.values()]
        assessed[tool] = dict(reported_ratings=sum(n for x,n in totals), questions=len(totals),
                             response_weighted_mean=sum(x*n for x,n in totals)/sum(n for x,n in totals),
                             question_mean=mean(x for x,n in totals))
    corpus_sets = {tool: {field:set().union(*(r[field] for r in records))
                          for field in ('urls','documents','hosts','domains')}
                   for tool,records in records_by_tool.items()}
    corpus_overlap = {field: {
        'intersection': len(corpus_sets[TOOLS[0]][field] & corpus_sets[TOOLS[1]][field]),
        'union': len(corpus_sets[TOOLS[0]][field] | corpus_sets[TOOLS[1]][field]),
        'jaccard': jaccard(corpus_sets[TOOLS[0]][field],corpus_sets[TOOLS[1]][field])}
        for field in ('urls','documents','hosts','domains')}
    cases = {}
    for qid in ('Q003','Q013','Q027','Q033','Q051','Q090','Q099','Q100'):
        cases[qid] = {
            tool: [dict(round=row['round'], flags=row['flags'], status=row['status'],
                        n_urls=len(row['urls']) if row['answer_text'] is not None else None,
                        n_domains=len(row['domains']) if row['answer_text'] is not None else None,
                        expected_host=row['reference_host'] if qid != 'Q051' and row['answer_text'] is not None else None,
                        urls=sorted(row['urls']),
                        primary_pair=any(p['round'] == row['round'] for p in groups[tool][qid]))
                   for row in (slots[qid,rnd,tool] for rnd in range(1,4))] for tool in TOOLS
        }
    results = dict(version='1.0', scheduled_attempts=len(slots), questions=len(prompts), rounds=3,
                   categories=category_data, assessment=assessed, case_evidence=cases,
                   available_case_captures=available_counts, sensitivity_bounds=missing_sensitivity(slots,pairs,prompts),
                   capture_exceptions=exceptions, bootstrap=dict(seed=SEED, replicates=RESAMPLES),
                   cohorts=summaries, correlations=correlation_rows, corpus_overlap=corpus_overlap,
                   document_role_panel=role_summary(groups))
    return {
        'results.json': results, 'source-domain-analysis.csv': domains,
        'source-category-analysis.csv': category_data, 'question-citation-metrics.csv': question_data,
        'citation-stability.csv': stable, 'source-quality-correlation.csv': correlation_rows,
    }


def write_or_check(path, payload, check):
    if check:
        require(path.read_bytes() == payload.encode('utf-8'), f'Output mismatch: {path.name}')
    else:
        path.write_bytes(payload.encode('utf-8'))


def verify_files(root, files):
    for row in files:
        path = root / row['path']
        require(path.stat().st_size == row['bytes'] and digest(path) == row['sha256'],
                f'Checksum failed: {path}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--benchmark', required=True, type=Path, help='Directory with original v2027.1 inputs')
    parser.add_argument('--quality', required=True, type=Path, help='Directory with original v2027.2 inputs')
    parser.add_argument('--out', default=ROOT, type=Path)
    parser.add_argument('--check', action='store_true', help='Verify manifests and reproduce outputs byte-for-byte')
    args = parser.parse_args()
    manifest = json.loads((ROOT / 'release-manifest.json').read_text(encoding='utf-8'))
    for key, path in (('benchmark',args.benchmark),('assessment',args.quality)):
        verify_files(path,manifest['upstream'][key]['files'])
    if args.check:
        verify_files(ROOT, manifest['files'])
    outputs = analyze(args.benchmark,args.quality)
    args.out.mkdir(parents=True,exist_ok=True)
    for name,value in outputs.items():
        if name.endswith('.json'):
            payload = json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False,sort_keys=True)+'\n'
        else:
            from io import StringIO
            stream = StringIO()
            writer = csv.DictWriter(stream,fieldnames=list(value[0]),lineterminator='\n')
            writer.writeheader()
            writer.writerows(value)
            payload = stream.getvalue()
        write_or_check(args.out / name,payload,args.check)
    print(f"{'Verified' if args.check else 'Generated'} {len(outputs)} analytical outputs.")


if __name__ == '__main__':
    main()
