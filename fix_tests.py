"""One-time repair of tests/test_settlement_pages.py. Delete this file afterwards."""
from pathlib import Path

NEW_TEST = '''def test_small_settlements_hold_only_some_of_the_races(owner_client, owner, srd_loaded):
    human = Race.objects.get(slug="human")
    race_counts = []

    for seed in range(20):
        town = Settlement.objects.create(
            owner=owner, name=f"Hamlet {seed}", population=30, seed=seed
        )
        town.dominant_races.add(human)
        response = owner_client.get(reverse("world:settlement_detail", args=[town.pk]))
        rows = response.context["race_rows"]

        assert sum(row["count"] for row in rows) == 30
        assert any(row["slug"] == "human" for row in rows)
        race_counts.append(len(rows))

    # Human always exists. Of the minorities only those near or above the 5%
    # line usually exist in a settlement of 30: never all seven races, and on
    # average only a few.
    assert min(race_counts) >= 1, race_counts
    assert max(race_counts) < 7, race_counts
    assert sum(race_counts) / len(race_counts) < 5, race_counts
'''

path = Path("tests/test_settlement_pages.py")
lines = path.read_text(encoding="utf-8").splitlines()

# Find the broken function.
start = next(
    i for i, line in enumerate(lines)
    if line.startswith("def test_small_settlements_do_not_contain_every_race")
)

# It ends at the next line that starts at column 0 (the next top-level code),
# or at the end of the file.
end = len(lines)
for i in range(start + 1, len(lines)):
    if lines[i] and not lines[i][0].isspace():
        end = i
        break

print(f"Removing lines {start + 1} to {end} ({end - start} lines).")
del lines[start:end]

# Keep what came before and after, and put the correct test at the end.
text = "\n".join(lines).rstrip() + "\n\n\n" + NEW_TEST
path.write_text(text, encoding="utf-8")
print("Done.")