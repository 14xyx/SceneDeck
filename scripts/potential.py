"""Source safeguards independent of the presentation topic. Never infer facts from an object name."""
import re

HARD = {'charts', 'tables', 'existing_timing', 'transition', 'formula_or_object', 'hidden'}
QUANTITY = re.compile(r'\d+(?:[.,]\d+)?\s*(?:[%％]|万元|亿元|元|千米|公里|毫秒|摄氏度|℃|°C|(?:km/h|km|kg|mm|cm|m/s|ms|mph|hz|mw)(?![A-Za-z]))', re.I)

def classify(text, tags):
    """Compatibility for prior callers. Only retain explicit annotations."""
    return list(tags)

def potential(tags, risks):
    """Topic labels are descriptive only, never a reason to animate a page."""
    return 'locked' if HARD.intersection(risks) else 'consider'

def evidence(text):
    """Keep the whole claim and its context even if a nearby edit was approved."""
    return [line for line in text.splitlines() if re.search(r'\d', line)]
