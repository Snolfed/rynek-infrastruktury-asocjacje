"""Algorytm Apriori (Agrawal, Srikant 1994): zbiory częste poziom po poziomie, potem reguły.

Na poziomie k kandydaci powstają przez łączenie zbiorów częstych z poziomu k-1 o wspólnym prefiksie,
odpadają przy przycinaniu, gdy któryś ich podzbiór (k-1)-elementowy nie jest częsty, a potem przez
za niskie wsparcie. Wsparcie liczone na reprezentacji pionowej: każdy zbiór częsty pamięta bity
transakcji, w których występuje, więc liczność kandydata to AND bitów dwóch rodziców.
"""

import time
from collections import defaultdict
from itertools import combinations

EXAMPLES = 5


def _level_stats(k, candidates, pruned, rejected, frequent, n, started):
    sup = lambda items: [{"zbior": list(c), "wsparcie": cnt / n} for c, cnt in items[:EXAMPLES]]
    return {"k": k, "kandydaci": len(candidates) + len(pruned), "odrzucone_przycinanie": len(pruned),
            "odrzucone_wsparcie": len(rejected), "czeste": len(frequent),
            "czas_ms": round((time.perf_counter() - started) * 1000, 2),
            "przyklady": {"przyciete": [list(c) for c in pruned[:EXAMPLES]],
                          "odrzucone": sup(sorted(rejected.items(), key=lambda x: -x[1])),
                          "czeste": sup(sorted(frequent.items(), key=lambda x: -x[1]))}}


def frequent_itemsets(transactions, min_support, max_length=None):
    """({k: {krotka posortowanych elementów: liczność}}, statystyki poziomów, liczba transakcji)."""
    tx = [set(t) for t in transactions]
    n = len(tx)
    if not n:
        return {}, [], 0
    started = time.perf_counter()
    bits = defaultdict(int)
    for i, t in enumerate(tx):
        for item in t:
            bits[(item,)] |= 1 << i
    counts = {c: b.bit_count() for c, b in bits.items()}
    frequent = {c: cnt for c, cnt in counts.items() if cnt / n >= min_support}
    rejected = {c: cnt for c, cnt in counts.items() if c not in frequent}
    levels = [_level_stats(1, list(counts), [], rejected, frequent, n, started)]
    result = {1: frequent} if frequent else {}
    bits = {c: bits[c] for c in frequent}

    k = 2
    while frequent and (max_length is None or k <= max_length):
        started = time.perf_counter()
        by_prefix = defaultdict(list)
        for c in sorted(frequent):
            by_prefix[c[:-1]].append(c)
        candidates, pruned = [], []
        for group in by_prefix.values():
            for a, b in combinations(group, 2):  # łączenie: wspólny prefiks k-2, różne ostatnie
                c = a + b[-1:]
                if all(c[:i] + c[i + 1:] in frequent for i in range(k - 2)):
                    candidates.append((c, a, b))
                else:  # przycinanie: podzbiory bez a[i] i b[i] dla i < k-2 muszą być częste
                    pruned.append(c)
        new_bits, frequent, rejected = {}, {}, {}
        for c, a, b in candidates:
            cb = bits[a] & bits[b]
            cnt = cb.bit_count()
            if cnt / n >= min_support:
                frequent[c], new_bits[c] = cnt, cb
            else:
                rejected[c] = cnt
        levels.append(_level_stats(k, [c for c, _, _ in candidates], pruned, rejected, frequent, n, started))
        if frequent:
            result[k] = frequent
        bits = new_bits
        k += 1
    return result, levels, n


def conviction(conf, sup_rhs):
    """P(nie Y) / P(nie Y | X): ∞ przy ufności 1; 1, gdy Y jest we wszystkich transakcjach (0/0, reguła nic nie mówi)."""
    if sup_rhs == 1:
        return 1.0
    return (1 - sup_rhs) / (1 - conf) if conf < 1 else float("inf")


def rules_from(itemsets, n, min_confidence):
    """Wszystkie reguły X → Y (X, Y niepuste i rozłączne, X ∪ Y częsty) z ufnością co najmniej progu."""
    count = {c: cnt for level in itemsets.values() for c, cnt in level.items()}
    rules = []
    for k, level in itemsets.items():
        if k < 2:
            continue
        for full, cnt in level.items():
            for r in range(1, k):
                for lhs in combinations(full, r):
                    conf = cnt / count[lhs]
                    if conf < min_confidence:
                        continue
                    rhs = tuple(i for i in full if i not in lhs)
                    sup_rhs = count[rhs] / n
                    rules.append({"lhs": lhs, "rhs": rhs, "liczba": cnt, "wsparcie": cnt / n,
                                  "ufnosc": conf, "lift": conf / sup_rhs,
                                  "conviction": conviction(conf, sup_rhs)})
    return rules


def apriori(transactions, min_support=0.1, min_confidence=0.5, max_length=None):
    """Zbiory częste, reguły i przebieg poziomów, jak efficient_apriori.apriori (plus poziomy)."""
    itemsets, levels, n = frequent_itemsets(transactions, min_support, max_length)
    started = time.perf_counter()
    rules = rules_from(itemsets, n, min_confidence)
    return {"n": n, "zbiory": itemsets, "reguly": rules, "poziomy": levels,
            "czas_regul_ms": round((time.perf_counter() - started) * 1000, 2)}
