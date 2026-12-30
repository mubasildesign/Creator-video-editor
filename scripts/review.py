"""Generate an offline review interface with timeline links and editable notes."""
from html import escape
import json
from pathlib import Path

from planning import output_time


def build(work,plan,pauses,intro,report):
    events=[(0,"Start"),(intro/30,"Presenter entry")]
    events.extend((output_time(x["start"],pauses,intro/30),x["layout"]+" entry") for x in plan["shots"])
    events.extend((output_time(x["end"],pauses,intro/30),"Return to presenter") for x in plan["shots"])
    events.extend((output_time(a/30,pauses,intro/30),"Pause splice") for a,_ in pauses)
    events.extend((output_time(r["start"],pauses,intro/30),"Narration repair") for r in plan["repairs"])
    events.extend((r["seconds"],r["kind"]+" sound cue") for r in report["mix"]["sound_cues"])
    if report["subscribe_seconds"] is not None:
        events.append((report["subscribe_seconds"],"Subscribe and bell"))
    events.extend([(report["duration_seconds"]*.50,"Midpoint"),(max(0,report["duration_seconds"]-2),"Ending")])
    events.extend((cue["start"], cue["label"]) for cue in plan.get("animations", []))
    buttons="".join(f'<button data-time="{t:.3f}">{int(t//60)}:{t%60:04.1f} · {escape(label)}</button>'
                    for t,label in sorted(set(events)))
    warnings="".join(f"<li>{escape(item)}</li>" for item in report["review_flags"])
    (work/"review.html").write_text(f'''<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Film review</title>
<style>
*{{box-sizing:border-box}} body{{margin:0;background:#faf9f4;color:#242622;font:16px/1.55 system-ui}}
main{{max-width:1040px;margin:auto;padding:28px 16px 60px}} h1{{margin:0 0 12px}} video{{width:100%;background:#201f1c}}
nav{{display:flex;flex-wrap:wrap;gap:7px}} button,textarea{{font:inherit;color:inherit}}
button{{background:white;border:1px solid #cfcbc2;border-radius:8px;padding:.4em .65em;cursor:pointer}}
textarea{{width:100%;min-height:130px;border:1px solid #cfcbc2;border-radius:8px;padding:12px}}
</style>
<main><h1>Film review</h1><video id="film" src="film.mp4" controls preload="metadata"></video>
<p><a href="captions.srt">Download captions</a> · <a href="report.json">Inspect export checks</a></p>
<h2>Jump to an edit</h2><nav>{buttons}</nav>
<h2>Reviewer checks</h2>
<ul>{warnings}<li>Check that any illustration or animated label lands on the line it explains.</li>
<li>Check camera jump coverage, dissolve tails and split-screen crops.</li>
<li>Read caption breaks and verify any names, numbers and replaced lines.</li>
<li>Listen to repairs, music ducking, button clicks and the ending.</li></ul>
<label for="notes"><strong>Reviewer notes</strong></label><textarea id="notes" placeholder="Timestamp, issue, proposed fix"></textarea>
<button id="save">Download review notes</button></main>
<script>
const film=document.querySelector('#film');
document.querySelectorAll('[data-time]').forEach(b=>b.addEventListener('click',()=>{{film.currentTime=Number(b.dataset.time);film.play().catch(()=>{{}})}}));
document.querySelector('#save').addEventListener('click',()=>{{
const result=URL.createObjectURL(new Blob([document.querySelector('#notes').value],{{type:'text/plain'}}));
const a=document.createElement('a');a.href=result;a.download='review-notes.txt';a.click();setTimeout(()=>URL.revokeObjectURL(result),500);
}});
</script></html>''',encoding="utf-8")
