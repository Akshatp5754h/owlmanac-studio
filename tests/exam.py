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
 "Great Molasses Flood": [("ok", "A wave of syrup crushed this city."), ("bad", "Sweet poison lingered for decades."), ("ok", "It moved at thirty-five miles an hour."), ("ok", "On hot days, you could still smell it."), ("bad", "Nobody was hurt.")],
 "Louis Antoine, Duke of Angoulême": [("bad", "The French Revolution won."), ("ok", "He was king for twenty minutes."), ("ok", "He never sat on the throne again."), ("bad", "He was beheaded in Paris.")],
 "Pope Celestine V": [("bad", "He found peace at last."), ("ok", "He died in prison."), ("ok", "This pope quit his job."), ("bad", "He ruled for thirty years."), ("ok", "The next pope locked him up.")],
}
# Whole films for the last look. "" = nothing wrong (most of these good stories were thrown away in bench run 7), else the part(s) with the fault.
def film(title, desc, s1, p2, s3, p4, s5):
    owl = lambda n, x, show=1: {"name": n, "characters": ["owl"], "line": x, "show": show}; pic = lambda n, x: {"name": n, "characters": ["man"], "line": "", "still": x, "move": "The camera moves slowly.", "show": 1}
    return {"title": title, "description": desc, "host": {"id": "owl"}, "shots": [owl("s1", s1), pic("s2", p2), owl("s3", s3, 0), pic("s4", p4), owl("s5", s5)]}
SHIP = ("The Ship Without a Crew", "In 1872 the Mary Celeste was found sailing with nobody aboard. The lifeboat was gone, and no one was ever seen again.", "This ship sailed on without her crew.", "Close on a wooden ship's wheel turning by itself.", "Only the lifeboat was gone.", "Wide view of the empty deck at dawn, sails up, nobody on board.", "Nobody was ever found.")
BEAR = ("The Bear Who Joined the Army", "Wojtek was a bear enlisted as a private in the Polish Army. At Monte Cassino he carried ammunition crates and was promoted to corporal.", "The Polish army once enlisted a bear.", "Close on a bear's furry paws holding a wooden ammunition crate.", "He carried shells under fire.", "Wide view of a brown bear walking with the crate past Polish soldiers on a rocky slope.", "They made him a corporal.")
BOY = ("A Boy's War on Birch Bark", "Onfim, a boy of six or seven in medieval Novgorod, scratched knights and enemies into birch bark. His drawings survived in the clay.", "This war was drawn by a seven year old.", "Close on a small hand scratching a line into birch bark.", "He made himself the knight.", "A small boy at a wooden table in candlelight, a piece of birch bark with a scratched rider in front of him.", "The mud kept it safe.")
LAST = ("One Minute Before Peace", "Henry Gunther charged a German machine gun at 10:59 a.m. on 11 November 1918. The armistice began one minute later.", "He died one minute before the war ended.", "Close on a muddy hand gripping a rifle in the fog.", "The Germans waved him back.", "An American soldier runs alone through fog toward a machine gun post.", "He kept running.")
def but(x, i, new): x = list(x); x[i] = new; return x
FILMS = [("", SHIP), ("", BEAR), ("", BOY), ("", LAST), ("s2 s4 s1", but(SHIP, 5, "Wide view of the deck, twenty sailors pull ropes and laugh, the captain stands at the wheel.")), ("s2 s4", but(BEAR, 5, "Wide view of a human soldier in uniform carrying the crate, no animal anywhere.")),
         ("s4", but(BOY, 5, "An old bearded monk at a table scratches a rider into birch bark.")), ("s5 s1", but(LAST, 6, "He lived to be ninety.")), ("s3", but(SHIP, 4, "Lifeboat were gone from ship.")), ("s3", but(BEAR, 4, "Bear turned into soldier of army.")),
         ("s1", but(BOY, 2, "The small boy who drew a war.")), ("s5", but(LAST, 6, "The peace that came too late."))]
# Three spoken lines each: good = worth filming, flat = really written by our AI in bench runs 7 to 9 and not worth it.
TELL = [("good", ("The army sent soldiers to fight the birds.", "The birds could not be beaten.", "The soldiers went home.")), ("good", ("The Polish army once enlisted a bear.", "He carried shells under fire.", "They made him a corporal.")),
        ("good", ("This ship sailed on without her crew.", "Only the lifeboat was gone.", "Nobody was ever found.")), ("good", ("A soldier fought on for thirty years.", "Nobody told him the war was over.", "His old commander came himself.")),
        ("flat", ("Darwin was tilted head over heels.", "He was drenched in water.", "History remembers the wetness.")), ("flat", ("Antony Beevor included the tale in his book.", "He cited no sources.", "It remains unverified.")),
        ("flat", ("Libya lost one tenth of its army.", "Trucks brought the surprise.", "They vanished in the dust.")), ("good", ("A teenager landed a plane in Red Square.", "The army let him pass by mistake.", "He went to prison.")), ("good", ("A crowd stole a mountain of cheese.", "They rolled the wheels down the street.", "Soldiers had to guard it.")),
        ("flat", ("He held the throne for twenty minutes.", "He abdicated in favor of a nephew.", "The revolution won.")), ("flat", ("Zwingli defended eating meat during Lent.", "His friend was arrested for it.", "The pastor won public support.")),
        ("flat", ("Lent brought fish to the front.", "The barrels were the wall.", "Debate continues."))]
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
    wrong = 0
    for want, x in FILMS:
        bad = write.review(film(*x)); right = set(bad) <= set(want.split()) and bool(bad) == bool(want); wrong += not right
        print("RIGHT" if right else "WRONG", "film", x[0], "| expected fault in:", want or "none", "| found:", bad or "none")
    print(f"FILM EXAM: {wrong} of {len(FILMS)} judged wrong")

    wrong = 0
    for want, x in TELL:
        points, strong = write.rank([x])[0]; plain = write.clear([x])[0]; strong = strong and plain; right = strong == (want == "good"); wrong += not right
        print("RIGHT" if right else "WRONG", want, points, strong, "clear" if plain else "unclear", "|", " / ".join(x))
    print(f"TELLING EXAM: {wrong} of {len(TELL)} judged wrong")
