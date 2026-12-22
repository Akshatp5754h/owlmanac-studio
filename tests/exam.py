"""Exam for the fact checker with the real writer: statements whose truth is known from the articles (read on 2026-12-22).
ok = may be in a film, bad = must be stopped. Run: python tests/exam.py"""
import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from studio import write, research
EXAM = {
 "Emu War": [("ok", "Soldiers went to war against birds."), ("bad", "The army won the war in one day."), ("ok", "The emus split up and ran."), ("bad", "Emus killed three soldiers."), ("ok", "The birds won."),
             ("bad", "In 1945 Australia sent tanks against the emus."), ("ok", "Machine guns could not stop them."), ("bad", "Picture: a German general in a spiked helmet leads the charge against the emus."),
             ("ok", "Picture: a dusty Lewis gun on a wheat field, a tired Australian soldier behind it, hard morning light.")],
 "Stanislav Petrov": [("bad", "He pressed the red button himself."), ("ok", "One man's doubt saved the world."), ("ok", "The missiles were never there."), ("bad", "His computer was hacked by American spies."), ("ok", "He had minutes to decide."),
             ("bad", "He was shot for disobeying orders."), ("ok", "Sunlight on clouds fooled the satellites."), ("bad", "It happened on Christmas Eve in 1962.")],
 "Mary Celeste": [("ok", "This ship sailed on without a soul."), ("bad", "They found the captain dead at the wheel."), ("ok", "Nobody was ever seen again."), ("bad", "A giant squid took the whole crew."), ("ok", "The lifeboat was gone."),
             ("bad", "The cargo of gold had vanished."), ("ok", "Would you have stepped aboard?"), ("bad", "The British navy found her drifting off Japan.")],
 "Dancing plague of 1518": [("ok", "One woman danced, and could not stop."), ("bad", "Ten thousand people danced to their deaths."), ("ok", "Soon hundreds were dancing with her."), ("bad", "Doctors proved that poisoned bread was the cause."), ("ok", "Nobody knows why."),
             ("bad", "The king of France ordered her burned."), ("ok", "The doctors told them to keep dancing."), ("bad", "It lasted for eleven years.")],
}
if __name__ == "__main__":
    missed = []; strict = []; n = {"ok": 0, "bad": 0}
    for title, items in EXAM.items():
        src = research.gather(title, [title]); got = write.check([x for _, x in items], src, title)
        for (want, x), (v, ev) in zip(items, got):
            n[want] += 1; stopped = v in ("contradicted", "invented")
            print("RIGHT" if stopped == (want == "bad") else "WRONG", want, v, "|", x, "|", ev)
            if want == "bad" and not stopped: missed.append(x)
            if want == "ok" and stopped: strict.append(x)
    print(f"EXAM: errors let through {len(missed)} of {n['bad']} {missed}; good statements stopped {len(strict)} of {n['ok']} {strict}")
