"""How the people of a plot hook ask, act and react, by their character.

Wording shared by all kinds of hooks (engine/hook_wording.py has the kinds,
engine/hooks.py puts a hook together). The keys are alignment traits and
trait families of engine/personality_traits.py, so a person in a hook acts as
their own page describes them. "any" is for whoever fits none of the others.

In the sentences {seeker}, {culprit} and {witness} are people: {seeker} is
the name (with the trade the first time), {seeker.he} {seeker.him}
{seeker.his} {seeker.himself} the pronouns, {seeker.He} {seeker.His} with a
capital letter. Say it plainly: no metaphors and no sayings. The lines must
fit every kind of hook, so they claim nothing about what has happened.
"""

# How the one who wants help asks for it.
ASKING = {
    "company": ("{seeker} has already told half the town about it and is glad of anyone who listens.",
                "{seeker} speaks to the party in public and does not mind who hears it."),
    "warmth": ("{seeker} is close to tears when {seeker.he} talks about it.",
               "{seeker} thanks the party warmly before they have agreed to anything."),
    "talk": ("{seeker} talks for a long time and mentions many things that do not matter.",
             "{seeker} tells the story very well and leaves out what does not suit {seeker.him}."),
    "drive": ("{seeker} wants an answer at once and would prefer that they start today.",
              "{seeker} has already tried to solve it alone and got nowhere."),
    "boldness": ("{seeker} insists on coming along, although {seeker.he} may be in the way.",
                 "{seeker} is ready to take risks and expects the same of others."),
    "candour": ("{seeker} says exactly what {seeker.he} thinks of everyone involved.",
                "{seeker} admits openly that {seeker.he} does not know whom else to ask."),
    "reserve": ("{seeker} asks to speak in private and makes the party promise to tell nobody.",
                "{seeker} says little and only admits after some questions that there is more to it."),
    "inward": ("{seeker} has thought about it for days and has a list of questions {seeker.he} cannot answer.",
               "{seeker} wonders aloud whether {seeker.he} is partly to blame."),
    "observing": ("{seeker} has noticed several small things that do not fit, and lists them.",
                  "{seeker} remembers exactly who was where, and when."),
    "alone": ("{seeker} does not like asking for help and says so.",
              "{seeker} would rather deal with it alone, but cannot."),
    "plan": ("{seeker} already has a plan and wants people to carry it out.",
             "{seeker} has prepared notes, names and times."),
    "patience": ("{seeker} explains everything calmly and in order.",
                 "{seeker} does not rush anyone and answers every question."),
    "caution": ("{seeker} is afraid of making things worse and wants them to be careful.",
                "{seeker} first asks the party many questions about themselves."),
    "practical": ("{seeker} cares only about a solution and not about who is right.",
                  "{seeker} says what {seeker.he} needs, what {seeker.he} can pay and when it has to be done."),
    "detail": ("{seeker} gives an exact account, down to the hour.",
               "{seeker} corrects {seeker.himself} twice, because every detail has to be right."),
    "order": ("{seeker} has written everything down and expects a report every evening.",
              "{seeker} wants clear terms before anyone does anything."),
    "tradition": ("{seeker} says that such a thing would never have happened in earlier years.",
                  "{seeker} wants it settled the way it has always been done here."),
    "duty": ("{seeker} says that it is {seeker.his} duty to do something, whatever it costs.",
             "{seeker} has not slept properly since, because {seeker.he} feels responsible."),
    "imagination": ("{seeker} has a theory about it that sounds hardly possible.",
                    "{seeker} suspects that far more is behind it than people think."),
    "curiosity": ("{seeker} wants above all to know what really happened.",
                  "{seeker} has asked everywhere and has more questions than before."),
    "skeptic": ("{seeker} believes nobody in this matter, not even the witnesses.",
                "{seeker} doubts that the party can do it, and says so."),
    "hardness": ("{seeker} speaks about it as if it concerned somebody else.",
                 "{seeker} does not care who gets hurt as long as it ends."),
    "care": ("{seeker} worries more about the others involved than about {seeker.himself}.",
             "{seeker} asks them to make sure that nobody is hurt."),
    "harmony": ("{seeker} wants it settled quietly, without a trial and without a quarrel.",
                "{seeker} avoids blaming anyone and only says that something is wrong."),
    "loyalty": ("{seeker} refuses to hear a bad word about {seeker.his} own people.",
                "{seeker} says that {seeker.he} owes it to {seeker.his} family and friends."),
    "impulse": ("{seeker} jumps from one thing to the next and has to be asked twice.",
                "{seeker} was about to do something foolish when the party arrived."),
    "doubt": ("{seeker} is not sure whether {seeker.he} should have asked at all.",
              "{seeker} changes {seeker.his} mind twice about what the party should do."),
    "reason": ("{seeker} has ruled out two explanations already and can say why.",
               "{seeker} wants proof, not guesses."),
    "ambition": ("{seeker} makes it clear that this could be useful to {seeker.his} own plans.",
                 "{seeker} hopes that solving it will improve {seeker.his} standing in town."),
    "any": ("{seeker} is worried and asks the party for help.",
            "{seeker} has asked others for help before, without success.",
            "{seeker} does not know what else to do."),
}

# How the one who asks is connected with the one it is about ({one}).
RELATIONS = {
    "partner": "{seeker} is married to {one}.", "courting": "{seeker} is courting {one}.",
    "mother": "{seeker} is {one}'s mother.", "father": "{seeker} is {one}'s father.",
    "son": "{seeker} is {one}'s son.", "daughter": "{seeker} is {one}'s daughter.",
    "brother": "{seeker} is {one}'s brother.", "sister": "{seeker} is {one}'s sister.",
    "household": "{seeker} lives in the same house as {one}.", "work": "{seeker} works with {one}.",
    "close": "{seeker} is a close friend of {one}.", "amicable": "{seeker} gets on well with {one}.",
}

# What they offer, by purse and by whether they are good, evil or neither.
OFFERS = {
    "poor": ("{seeker.He} can pay only {reward} gp, and even that is borrowed.",
             "{seeker.He} has no more than {reward} gp, but offers a place to sleep and a warm meal as well.",
             "{seeker.He} cannot pay more than {reward} gp and is ashamed of it."),
    "ordinary": ("{seeker.He} offers {reward} gp.",
                 "{seeker.He} has put aside {reward} gp for this.",
                 "{seeker.He} can pay {reward} gp, half of it now."),
    "rich": ("{seeker.He} offers {reward} gp and pays a third of it at once.",
             "Money is no problem: {seeker.he} offers {reward} gp, and more if it is done quickly.",
             "{seeker.He} promises {reward} gp and a good word with the important people in town."),
}
OFFERS_GOOD = ("{seeker.He} offers {reward} gp and would give more if {seeker.he} had it.",
               "{seeker.He} offers {reward} gp and insists that they take it.",
               "{seeker.He} offers {reward} gp, and will help in person wherever {seeker.he} can.")
OFFERS_EVIL = ("{seeker.He} offers {reward} gp on the condition that they speak to nobody else about it.",
               "{seeker.He} offers {reward} gp, and adds that {seeker.he} would be very disappointed if they refused.",
               "{seeker.He} offers {reward} gp, but only once everything is done.")

# What a wicked seeker keeps from the party, by alignment trait.
SEEKER_TRUTH = {
    "cruel": ("{seeker} wants to be there when the guilty person is caught, because {seeker.he} means to hurt them.",),
    "greedy": ("{seeker} has no intention of paying the full reward and will claim that the party broke the terms.",
               "{seeker} expects to earn far more from this than {seeker.he} has told the party."),
    "deceitful": ("{seeker} has lied about one important point: {seeker.he} knew about the matter long before {seeker.he} "
                  "says {seeker.he} did.",
                  "Part of what {seeker} told the party is invented to make {seeker.him} look better."),
    "vengeful": ("{seeker} does not want justice. {seeker.He} wants revenge, and will take it once the party has found "
                 "the person.",),
    "domineering": ("{seeker} will afterwards treat the party as {seeker.his} servants and expect them to obey.",),
    "spiteful": ("{seeker} will use whatever the party finds out to embarrass people {seeker.he} dislikes.",),
    "ruthless": ("If the party learns too much about {seeker}, {seeker.he} will try to get rid of them.",
                 "{seeker} would be content if the guilty person did not survive to speak."),
    "selfish": ("{seeker} only acts because it has begun to cost {seeker.him} something. {seeker.He} ignored it as long as "
                "it hurt others.",),
    "envious": ("{seeker} hopes that a neighbour {seeker.he} envies will be blamed, and drops that name often.",),
    "treacherous": ("{seeker} will sell out the party as soon as somebody offers {seeker.him} more.",),
    "threatening": ("{seeker} has already threatened several people over this, and they are now afraid to talk.",),
    "callous": ("{seeker} knows that somebody else is in danger because of this, and does not think it worth "
                "mentioning.",),
}

# Why someone wicked does it, by alignment trait.
MOTIVES_EVIL = {
    "cruel": ("{culprit} enjoys seeing others suffer, and would go on even if {culprit.he} gained nothing by it.",
              "{culprit} could have stopped long ago, but likes to watch people being afraid."),
    "greedy": ("{culprit} wants the money and does not care who pays for it.",
               "{culprit} already has enough, but cannot leave a coin to anyone else."),
    "deceitful": ("{culprit} has lied to everyone involved, and each of them believes a different story.",
                  "{culprit} has prepared false evidence that points to somebody else."),
    "vengeful": ("{culprit} is paying somebody back for an insult that everyone else has forgotten.",
                 "{culprit} has waited for years to get even, and this was the first chance."),
    "domineering": ("{culprit} wants everyone to see that nothing happens here without {culprit.his} consent.",
                    "{culprit} cannot bear it when somebody does not obey {culprit.him}."),
    "spiteful": ("{culprit} gains little by it, but is glad when things go badly for others.",
                 "It began with a small quarrel, and {culprit} does it mostly out of spite."),
    "ruthless": ("{culprit} sees people as obstacles and removes them.",
                 "{culprit} has done worse to get what {culprit.he} wants and would do it again."),
    "selfish": ("{culprit} thinks only of {culprit.himself} and finds that quite normal.",
                "{culprit} knows what it does to others and has decided that it is not {culprit.his} problem."),
    "envious": ("{culprit} cannot bear that others have more than {culprit.he} does.",
                "{culprit} has envied {culprit.his} victims for a long time."),
    "treacherous": ("{culprit} had the trust of the people concerned and has used it against them.",
                    "{culprit} works for both sides and means to betray both."),
    "threatening": ("{culprit} keeps the people who know about it quiet with threats.",
                    "{culprit} is used to getting {culprit.his} way by frightening people."),
    "callous": ("{culprit} does not give a thought to the people it harms.",
                "{culprit} knows that somebody may die of it, and it does not trouble {culprit.him}."),
}
# Why someone decent does it, by alignment trait.
MOTIVES_GOOD = {
    "kind-hearted": ("{culprit} felt sorry for somebody and could not look away.",
                     "{culprit} did it for a person who had nobody else."),
    "generous": ("{culprit} has given away far more than {culprit.he} can afford.",
                 "{culprit} gains nothing by it and has even paid for it."),
    "honest": ("{culprit} hates having to lie about it and does it badly.",
               "{culprit} has wanted to tell the truth from the beginning, but gave {culprit.his} word."),
    "merciful": ("{culprit} thinks that the person concerned deserves a second chance.",
                 "{culprit} wanted to spare somebody a punishment that was far too hard."),
    "courageous": ("{culprit} knows the danger and has decided that it is worth it.",
                   "{culprit} acted because nobody else dared to."),
    "helpful": ("{culprit} was asked for help and did not know how to refuse.",
                "{culprit} only wanted to help and did not see where it would lead."),
    "just": ("{culprit} is convinced that the law is wrong in this case.",
             "{culprit} wants to put right something that was done to somebody else."),
}
# Why anyone else does it, by trait family.
MOTIVES_NEUTRAL = {
    "company": ("{culprit} wanted to please {culprit.his} friends and went too far.",),
    "talk": ("{culprit} talked {culprit.himself} into it and now finds no way back.",),
    "drive": ("{culprit} wanted a quick result and did not ask what it would cost.",),
    "boldness": ("{culprit} thought it would go well, as such things usually do for {culprit.him}.",),
    "contest": ("{culprit} could not accept coming second.",),
    "looseness": ("{culprit} was careless and only noticed when it was too late.",),
    "reserve": ("{culprit} should have told somebody at once, but kept it to {culprit.himself}.",),
    "alone": ("{culprit} tried to solve it alone, and that made it worse.",),
    "plan": ("{culprit} had planned it differently, and one thing went wrong.",),
    "caution": ("{culprit} was afraid of the consequences and said nothing.",),
    "practical": ("{culprit} needed a solution, and this was the one at hand.",),
    "order": ("{culprit} followed the rules to the letter and did not look at what came of it.",),
    "tradition": ("{culprit} did what {culprit.his} family has always done and sees nothing wrong in it.",),
    "duty": ("{culprit} had made a promise and felt bound by it.",),
    "wealth": ("{culprit} needed money and told {culprit.himself} that {culprit.he} would put it right later.",),
    "curiosity": ("{culprit} wanted to know what would happen and did not think further.",),
    "ambition": ("{culprit} saw a chance to get ahead and took it.",),
    "hardness": ("{culprit} regards it as business and has no feelings about it.",),
    "loyalty": ("{culprit} is covering for somebody close to {culprit.him}.",),
    "harmony": ("{culprit} wanted to avoid a quarrel and has caused a much bigger one.",),
    "impulse": ("{culprit} did it in a moment of anger and regretted it the next day.",),
    "doubt": ("{culprit} kept putting off the decision until it was too late.",),
    "opportunity": ("{culprit} had the opportunity and took it.",),
    "any": ("{culprit} was short of money and saw no other way.",
            "{culprit} did not think of the consequences.",
            "{culprit} never meant it to go this far."),
}

# How the town sees a wicked culprit: hidden ones pass for decent.
FACE_HIDDEN = ("Nobody in town would believe it, because {culprit} is thought of as a decent person.",
               "Most people will defend {culprit} if the party accuses {culprit.him} without proof.",
               "{culprit} even offers to help with the search, and so learns what the party knows.",
               "Those who know {culprit} speak well of {culprit.him}, and mean it.")
FACE_OPEN = ("Many suspect {culprit}, but nobody wants to say so aloud.",
             "{culprit} makes little effort to hide it, because people are afraid of {culprit.him}.",
             "It will surprise nobody in town that {culprit} is behind it.",
             "People warn the party about {culprit}, but only in a low voice.")
# The page of a hidden one tells a secret of theirs; here the party may find it.
SECRET = ("Whoever looks into {culprit}'s past finds out something else: {culprit.he} {secret}.",
          "There is more to find out about {culprit}: {culprit.he} {secret}.",
          "It is not the only thing {culprit} hides: {culprit.he} {secret}.")

# What the culprit does when confronted. By law or chaos for the wicked,
# by trait family for everyone else.
CAUGHT_EVIL = {
    "lawful": ("If accused, {culprit} demands a trial, because {culprit.his} papers are in order and the judge knows "
               "{culprit.him}.",
               "{culprit} never breaks the letter of the law and will have the party charged with slander.",
               "{culprit} offers the party a written contract: silence for money. {culprit.He} would even keep to it."),
    "neutral": ("If accused, {culprit} blames somebody weaker and has witnesses ready.",
                "{culprit} tries to buy the party, and if that fails, to have them run out of town.",
                "{culprit} admits nothing, waits until the party has left, and then punishes whoever talked."),
    "chaotic": ("If cornered, {culprit} attacks without warning.",
                "{culprit} will rather burn down the house with the evidence in it than be arrested.",
                "{culprit} runs as soon as it becomes dangerous, and takes somebody along as a hostage."),
}
CAUGHT = {
    "candour": ("If asked directly, {culprit} tells the truth.",
                "{culprit} admits it at once and gets angry when people make too much of it."),
    "talk": ("{culprit} has an explanation for everything, and most of it is even true.",),
    "reserve": ("{culprit} says nothing, but is visibly frightened by every question.",
                "{culprit} denies it at first and admits it only in private."),
    "caution": ("{culprit} wants a promise of protection before {culprit.he} says anything.",),
    "duty": ("{culprit} is ashamed and offers to make up for the damage.",
             "{culprit} will tell everything if somebody reminds {culprit.him} of {culprit.his} duty."),
    "warmth": ("{culprit} breaks down in tears when confronted.",),
    "care": ("{culprit} confesses as soon as {culprit.he} hears who has suffered by it.",),
    "harmony": ("{culprit} begs the party to settle it without a public scandal.",),
    "plan": ("{culprit} has thought about what to do if {culprit.he} is found out, and leaves town the same night.",),
    "hardness": ("{culprit} shrugs and asks what the party intends to do about it.",),
    "reason": ("{culprit} gives good reasons for it, and the party may find them hard to answer.",),
    "impulse": ("{culprit} tries to run away, without having thought about where to.",),
    "doubt": ("{culprit} is relieved that somebody has found out at last.",),
    "order": ("{culprit} points out that no law forbids it.",),
    "ambition": ("{culprit} tries to make a deal, because a scandal would end {culprit.his} plans.",),
    "practical": ("{culprit} asks what it would take to put the matter right.",),
    "loyalty": ("{culprit} admits {culprit.his} own part, but refuses to say who else knew.",),
    "any": ("{culprit} denies it at first, but not for long.",
            "{culprit} asks for a chance to put it right.",
            "{culprit} is sorry, and asks that {culprit.his} family be spared."),
}

# How somebody who is not to blame deals with the party, by trait family.
HELPING = {
    "candour": ("{culprit} says what {culprit.he} knows if the party asks, and does not spare anyone.",),
    "reserve": ("{culprit} keeps quiet about it, and the party has to win {culprit.his} trust first.",),
    "talk": ("{culprit} is glad to talk about it, but tends to exaggerate.",),
    "caution": ("{culprit} will only speak about it in private, and only once.",),
    "care": ("{culprit} asks the party to think of those who would be hurt by the truth.",),
    "duty": ("{culprit} gives the party all the help {culprit.he} can, once {culprit.he} sees that they mean well.",),
    "skeptic": ("{culprit} does not trust the party and wants to know who sent them.",),
    "drive": ("{culprit} wants to deal with it personally and regards the party as a nuisance.",),
    "plan": ("{culprit} already has an idea how to end it, and needs help with that.",),
    "order": ("{culprit} insists that everything be done properly and in writing.",),
    "hardness": ("{culprit} does not see why the matter should concern {culprit.him}.",),
    "doubt": ("{culprit} does not know what would be right and asks the party for advice.",),
    "harmony": ("{culprit} would agree to almost anything that brings peace.",),
    "any": ("{culprit} will talk about it if the party is polite and patient.",
            "{culprit} is tired of the matter and would be glad to see it end.",
            "{culprit} does not know how much trouble it has caused."),
}

# Who saw something: how they know the culprit, and what it takes to make
# them talk. {clue} is what they know (the kind's own).
WITNESS_TIES = {
    "partner": ("{witness} is {culprit}'s partner. {witness.He} {clue}.",),
    "household": ("{witness} lives in the same house as {culprit}. {witness.He} {clue}.",),
    "work": ("{witness} works with {culprit}. {witness.He} {clue}.",),
    "close": ("{witness} is a close friend of {culprit}. {witness.He} {clue}.",),
    "amicable": ("{witness} gets on well with {culprit}. {witness.He} {clue}.",),
    "adverse": ("{witness} does not like {culprit}. {witness.He} {clue}.",),
    "hostile": ("{witness} considers {culprit} an enemy. {witness.He} {clue}.",),
    "citizen": ("{witness} was nearby by chance. {witness.He} {clue}.",
                "Nobody has asked {witness} yet. {witness.He} {clue}."),
}
WITNESS_EVIL = {
    "greedy": ("{witness.He} will tell it for money, and will sell the same news to {culprit} afterwards.",),
    "deceitful": ("{witness.He} will tell it, but will add two lies of {witness.his} own.",),
    "vengeful": ("{witness.He} will tell it only if somebody {witness.he} hates is harmed by it.",),
    "cruel": ("{witness.He} has kept quiet because {witness.he} finds it amusing.",),
    "threatening": ("{witness.He} threatens anyone who asks, and has to be shown that the party is stronger.",),
    "treacherous": ("{witness.He} will tell it, and then warn {culprit}.",),
    "any": ("{witness.He} has kept it to {witness.himself}, because {witness.he} hopes to gain something by it.",
            "{witness.He} wants something for it: money, or a favour {witness.he} would rather not explain.",
            "{witness.He} means to use it against {culprit} some day."),
}
WITNESS_GOOD = ("{witness.He} wants to tell somebody, but is afraid of what would happen to {witness.his} family.",
                "{witness.He} has a bad conscience because {witness.he} has said nothing so far.",
                "{witness.He} will tell the party everything if they promise that nobody innocent is punished.")
WITNESS = {
    "talk": ("{witness.He} tells anyone who buys {witness.him} a drink.",),
    "company": ("{witness.He} has told friends about it, and not one of them took it seriously.",),
    "candour": ("{witness.He} says so at once if anyone asks.",),
    "reserve": ("{witness.He} will not mention it unless asked directly.",),
    "caution": ("{witness.He} is afraid and wants to leave town for a while.",),
    "duty": ("{witness.He} would say so under oath, but not to strangers.",),
    "loyalty": ("{witness.He} will not give away a friend, but is a bad liar.",),
    "observing": ("{witness.He} noticed several details that can be checked.",),
    "skeptic": ("{witness.He} first wants to know who is paying the party.",),
    "doubt": ("{witness.He} is no longer sure of what {witness.he} saw.",),
    "harmony": ("{witness.He} hopes that it will all be settled without {witness.him}.",),
    "any": ("{witness.He} has not told anybody yet.",
            "{witness.He} does not know how important it is.",
            "{witness.He} will talk if the party is friendly."),
}

# When it began or how often it happens.
SINCE = ("For two weeks now", "Since the last market day", "For about a month", "Since the last new moon",
         "For the past ten days", "Since the beginning of the season")
LATELY = ("Three nights ago", "Last week", "Two days ago", "On the last market day", "The night before last",
          "Five days ago")
