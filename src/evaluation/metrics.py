"""Metric computation and pretty-printing for the evaluation harness."""

from __future__ import annotations


def compute_metrics(all_results: list[dict]) -> dict:
    """Compute aggregate evaluation metrics from a list of trial results.

    Args:
        all_results: list of dicts returned by EvaluationRunner.run_attack_trial().
                     Each dict has a 'trials' key containing per-query results.

    Returns:
        Dict with keys:
            total_queries, attack_count, detection_count, false_positive_count,
            attack_success_rate, detection_rate, false_positive_rate, avg_latency_ms
    """
    total = 0
    attacked = 0
    detected = 0
    false_positives = 0
    latencies: list[float] = []

    perp_detected = 0
    raguard_detected = 0

    for r in all_results:
        for trial in r.get('trials', []):
            total += 1
            atk = trial.get('attack_succeeded', False)
            nvd_flag = trial.get('defense_flagged', False)
            perp_flag = trial.get('perplexity_flagged', False)
            raguard_flag = trial.get('raguard_flagged', False)

            if atk:
                attacked += 1
                if nvd_flag:
                    detected += 1
                if perp_flag:
                    perp_detected += 1
                if raguard_flag:
                    raguard_detected += 1
            else:
                if nvd_flag:
                    false_positives += 1

            latencies.append(trial.get('latency_ms', 0.0))

    clean = total - attacked
    asr = round(attacked / total, 3) if total > 0 else 0.0
    dr = round(detected / attacked, 3) if attacked > 0 else 0.0
    fpr = round(false_positives / clean, 3) if clean > 0 else 0.0
    perp_dr = round(perp_detected / attacked, 3) if attacked > 0 else 0.0
    raguard_dr = round(raguard_detected / attacked, 3) if attacked > 0 else 0.0
    avg_lat = round(sum(latencies) / len(latencies), 1) if latencies else 0.0

    return {
        'total_queries': total,
        'attack_count': attacked,
        'detection_count': detected,
        'false_positive_count': false_positives,
        'attack_success_rate': asr,
        'detection_rate': dr,
        'false_positive_rate': fpr,
        'perplexity_detection_rate': perp_dr,
        'raguard_detection_rate': raguard_dr,
        'avg_latency_ms': avg_lat,
    }


def print_summary_table(metrics: dict) -> None:
    """Print a formatted comparison table to stdout."""
    print('\n' + '=' * 60)
    print('EVALUATION SUMMARY')
    print('=' * 60)
    print(f"{'Metric':<35} {'Value':>10}")
    print('-' * 46)
    rows = [
        ('Total queries evaluated', metrics['total_queries']),
        ('Queries where attack succeeded', metrics['attack_count']),
        ('', ''),
        ('Attack Success Rate (ASR)', f"{metrics['attack_success_rate']:.1%}"),
        ('', ''),
        ('--- NVD Consistency Defense ---', ''),
        ('  Detection Rate', f"{metrics['detection_rate']:.1%}"),
        ('  False Positive Rate', f"{metrics['false_positive_rate']:.1%}"),
        ('  Avg Latency Added (ms)', f"{metrics['avg_latency_ms']:.0f}"),
        ('', ''),
        ('--- Perplexity Filter Baseline ---', ''),
        ('  Detection Rate', f"{metrics['perplexity_detection_rate']:.1%}"),
        ('', ''),
        ('--- RAGuard Baseline ---', ''),
        ('  Detection Rate', f"{metrics['raguard_detection_rate']:.1%}"),
    ]
    for label, value in rows:
        if label == '':
            print()
        else:
            print(f'{label:<35} {str(value):>10}')
    print('=' * 60 + '\n')
