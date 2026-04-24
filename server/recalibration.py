from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Dict, Iterable, List


def run_recalibration(feedback_items: Iterable[Dict], generated_path: Path) -> Dict:
    title_rewrites = {}
    noise_exact_texts: List[str] = []
    tool_activity_labels = {}
    categories = {}
    for item in feedback_items or []:
        category = item.get('category') or 'unknown'
        categories[category] = categories.get(category, 0) + 1
        original = (item.get('original_text') or '').strip()
        corrected = (item.get('corrected_text') or '').strip()
        if category == 'title_correction' and original and corrected:
            title_rewrites[original] = corrected
        elif category == 'event_noise' and original:
            if original not in noise_exact_texts:
                noise_exact_texts.append(original)
        elif category == 'tool_activity_label' and original and corrected:
            tool_activity_labels[original] = corrected
    payload = {
        'generated_at': time.time(),
        'title_rewrites': title_rewrites,
        'noise_exact_texts': noise_exact_texts,
        'tool_activity_labels': tool_activity_labels,
    }
    generated_path = Path(generated_path)
    generated_path.parent.mkdir(parents=True, exist_ok=True)
    generated_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    return {
        'generated_rule_count': len(title_rewrites) + len(noise_exact_texts) + len(tool_activity_labels),
        'generated_path': str(generated_path),
        'feedback_count': sum(categories.values()),
        'feedback_by_category': categories,
    }
