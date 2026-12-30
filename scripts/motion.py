"""Generate timed on-screen labels and step indicators in an existing ASS timeline."""
from captions import clock


def motion_events(cues, width, height, duration, style):
    rows = []
    previous_end = 0
    for cue in sorted(cues, key=lambda item: item["start"]):
        start, end = float(cue["start"]), float(cue["end"])
        if not previous_end <= start < end <= duration or end - start < 0.4:
            raise ValueError("Animation cues need separate, in-range intervals of at least 0.4 seconds.")
        previous_end = end
        label = cue["label"].strip()
        if not label or len(label) > 60:
            raise ValueError("Use a short animation label of 1–60 characters.")
        label = " ".join(label.split()).translate(str.maketrans({"\\": "／", "{": "｛", "}": "｝"}))
        step = cue.get("step")
        if step is not None:
            total = cue.get("total")
            if type(step) is not int or type(total) is not int or not 1 <= step <= total:
                raise ValueError("A step indicator needs integers with 1 <= step <= total.")
            label = f"{step}/{total}   {label}"
        x = round(width * .08)
        y = round(height * .14)
        size = round(min(width, height) * .045)
        tags = (rf"\an7\move({x-36},{y},{x},{y},0,240)\fad(140,120)"
                rf"\fs{size}\b1\bord3\shad1\1c&HFFFFFF&\3c&H222222&")
        rows.append(f"Dialogue: 8,{clock(start)},{clock(end)},{style},,0,0,0,,{{{tags}}}{label}\n")
    return "".join(rows)
