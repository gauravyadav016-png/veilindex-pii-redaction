"""Check-digit algorithms. They raise confidence; they never veto a match (OCR errors break them)."""
_D = [[0,1,2,3,4,5,6,7,8,9],[1,2,3,4,0,6,7,8,9,5],[2,3,4,0,1,7,8,9,5,6],[3,4,0,1,2,8,9,5,6,7],
      [4,0,1,2,3,9,5,6,7,8],[5,9,8,7,6,0,4,3,2,1],[6,5,9,8,7,1,0,4,3,2],[7,6,5,9,8,2,1,0,4,3],
      [8,7,6,5,9,3,2,1,0,4],[9,8,7,6,5,4,3,2,1,0]]
_P = [[0,1,2,3,4,5,6,7,8,9],[1,5,7,6,2,8,3,0,9,4],[5,8,0,3,7,9,6,1,4,2],[8,9,1,6,0,4,3,5,2,7],
      [9,4,5,3,1,2,6,8,7,0],[4,2,8,6,5,7,3,9,0,1],[2,7,9,3,8,0,6,4,1,5],[7,0,4,6,9,1,3,2,5,8]]
_B36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _digits(s: str) -> list[int]:
    return [int(c) for c in s if c.isascii() and c.isdigit()]


def verhoeff_ok(s: str) -> bool:
    c = 0
    for i, d in enumerate(reversed(_digits(s))):
        c = _D[c][_P[i % 8][d]]
    return c == 0


def verhoeff_append(s: str) -> str:
    return next(s + str(d) for d in range(10) if verhoeff_ok(s + str(d)))


def luhn_ok(s: str) -> bool:
    t = 0
    for i, d in enumerate(reversed(_digits(s))):
        d = d * 2 if i % 2 else d
        t += d - 9 if d > 9 else d
    return t % 10 == 0


def luhn_append(s: str) -> str:
    return next(s + str(d) for d in range(10) if luhn_ok(s + str(d)))


def gstin_check(first14: str) -> str:
    t = 0
    for i, ch in enumerate(first14):
        p = _B36.index(ch) * (2 if i % 2 else 1)
        t += p // 36 + p % 36
    return _B36[(36 - t % 36) % 36]


def gstin_ok(s: str) -> bool:
    s = s.upper()
    return len(s) == 15 and all(c in _B36 for c in s) and gstin_check(s[:14]) == s[14]
