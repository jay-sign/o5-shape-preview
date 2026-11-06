def format_digital_timer(total_seconds):
    s = max(0, int(total_seconds or 0))
    days = s // 86400
    hrs = (s % 86400) // 3600
    mins = (s % 3600) // 60
    secs = s % 60

    if days > 0:
        return f"{days}d {hrs}h {mins:02d}m"
    if hrs > 0:
        return f"{hrs}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"

def format_duration(total_seconds):
    if total_seconds is None or total_seconds <= 0:
        return "0s"
    s = max(0, int(round(total_seconds)))
    days = s // 86400
    hrs = (s % 86400) // 3600
    mins = (s % 3600) // 60
    secs = s % 60

    if days > 0:
        return f"{days}d {hrs}h {mins:02d}m"
    if hrs > 0:
        return f"{hrs}h {mins:02d}m {secs:02d}s" if mins > 0 else f"{hrs}h {secs:02d}s"
    if mins > 0:
        return f"{mins}m {secs:02d}s"
    return f"{secs}s"

test_values = [0, 45, 75, 3599, 3600, 3725, 7200, 86400, 93780]
for val in test_values:
    print(f"{val}s -> Digital: '{format_digital_timer(val)}' | Text: '{format_duration(val)}'")
