def is_leap(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def days_in_month(year, month):
    days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    if month == 2 and is_leap(year):
        return 29
    return days[month - 1]


def parse_duration(text):
    """'1h30m' -> 분(int). 'h', 'm' 단위 지원."""
    total = 0
    num = ""
    for ch in text:
        if ch.isdigit():
            num += ch
        elif ch == "h":
            total += int(num) * 60
            num = ""
        elif ch == "m":
            total += int(num)
            num = ""
    if num:
        total += int(num)  # 단위 없는 숫자는 분
    return total
