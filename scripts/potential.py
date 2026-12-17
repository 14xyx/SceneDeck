"""Source-derived evidence and scene hints. Never infer facts from an object name."""
import re

HARD = {'charts', 'tables', 'existing_timing', 'transition', 'formula_or_object', 'hidden'}
QUANTITY = re.compile(r'\d+(?:[.,]\d+)?\s*(?:[%％]|万元|亿元|元|千米|公里|毫秒|摄氏度|℃|°C|(?:km/h|km|kg|mm|cm|m/s|ms|mph|hz|mw)(?![A-Za-z]))', re.I)
YEAR = re.compile(r'(?<![0-9])(?:1[5-9]|20|21)\d{2}(?![0-9])')
EQUIPMENT = re.compile(r'试验平台|实验平台|科研重器|试验台|设备|装置|仪器|机床|发动机|传感器|\b(?:equipment|apparatus|test (?:rig|bench)|engine|instrument|sensor)\b', re.I)
TIME = re.compile(r'时间轴|校史|发展历程|演进史|\btimeline\b', re.I)

def classify(text, tags):
    tags = list(tags)
    if EQUIPMENT.search(text) and 'object' not in tags:
        tags.insert(0, 'object')
    if 'time' not in tags and (TIME.search(text) or len(set(YEAR.findall(text))) >= 3):
        tags.insert(0, 'time')
    return tags

def potential(tags, risks):
    if HARD.intersection(risks):
        return 'locked'
    if set(tags).intersection({'object','time','route','process','environment','math'}):
        return 'high'
    return 'consider'

def evidence(text):
    """Keep the whole claim and its context even if a nearby edit was approved."""
    return [line for line in text.splitlines() if re.search(r'\d', line)]
