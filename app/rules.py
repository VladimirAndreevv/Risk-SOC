def score(r):
    """Educational deterministic risk scoring; not a trained ML model."""
    amount=float(r['amount']); matches=[]
    if amount>50000: matches.append((85,'Крупная сумма',1))
    if int(r.get('velocity',0))>=6: matches.append((90,'Частые операции',6))
    if r.get('new_device'): matches.append((65,'Новое устройство',7))
    if r.get('currency')!='RUB': matches.append((50,'Иностранная валюта',5))
    if not matches: return 10,'Обычная операция',3
    strongest=max(matches,key=lambda x:x[0]); return min(100,strongest[0]+5*(len(matches)-1)), ' + '.join(x[1] for x in matches), strongest[2]
