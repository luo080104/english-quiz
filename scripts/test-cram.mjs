import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { build } from "esbuild";

// Bundle the same TS modules as the app, including Vite's base URL substitution.
const bundle = await build({
  stdin: {
    contents: 'export * from "./src/store"; export { drawExam } from "./src/examDraw"; export { buildCram } from "./src/cram"; export { loadBank } from "./src/bank";',
    resolveDir: process.cwd(),
  },
  bundle: true, format: "esm", write: false,
  define: { "import.meta.env.BASE_URL": '"/"' },
});
const app = await import("data:text/javascript;base64," + Buffer.from(bundle.outputFiles[0].contents).toString("base64"));
const id = "sample-1";
const mem = new Map();
globalThis.localStorage = { getItem: k => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, v) };
globalThis.fetch = async () => Response.json({ questions: [{ id, answer: ["B"], originalNumber: 1 }] });
await app.loadBank();
beforeEach(() => { mem.clear(); app.reloadState(); });

function answer(correct) {
  app.recordPracticeAnswer(id, correct ? ["B"] : ["A"], correct);
}

function groups() {
  return app.buildCram().groups.filter(g => g.ids.includes(id)).map(g => g.key);
}

test("wrong, correct, wrong re-enters the ordered list and preserves totals", () => {
  answer(false);
  assert.deepEqual(groups(), ["notfixed", "never"]);
  answer(true);
  assert.equal(app.buildCram().total, 0);
  answer(false);
  assert.deepEqual(app.buildCram().ordered.map(q => q.id), [id]);
  assert.deepEqual(groups(), ["notfixed"]);
  const w = app.state().wrongbook[id];
  const r = app.state().practice.records[id];
  assert.deepEqual([w.wrongCount, w.correctAfterWrong, r.attempts, r.correctCount, r.wrongCount], [2, 1, 3, 1, 2]);
});

test("unscored answers retain the previous correction state through backup and reload", () => {
  answer(false);
  for (const corrected of [false, true]) {
    if (corrected) answer(true);
    answer(null);
    const backup = app.exportBackup();
    app.clearLearningData();
    assert.ok(app.importBackup(backup).ok);
    app.reloadState();
    assert.equal(groups().includes("notfixed"), !corrected);
    assert.equal(app.state().wrongbook[id].correctAfterWrong, Number(corrected));
  }
});

test("archiving hides both practice groups while keeping flag and exam evidence", () => {
  answer(false);
  app.archiveWrong(id);
  assert.deepEqual(groups(), []);
  app.toggleFlag(id);
  app.state().exams.push({ submittedAt: 1, questionIds: [id], answers: { [id]: ["A"] } });
  assert.deepEqual(groups(), ["sim", "flag"]);
  assert.equal(app.buildCram().total, 1);
});

test("manual return and another wrong answer each reactivate an archived correction", () => {
  answer(false);
  answer(true);
  app.archiveWrong(id);
  app.unarchiveWrong(id);
  assert.deepEqual(groups(), ["notfixed"]);
  assert.equal(app.state().wrongbook[id].wrongCount, 1);
  answer(true);
  app.archiveWrong(id);
  answer(false);
  assert.deepEqual(app.archivedWrongIds(), []);
  assert.deepEqual(groups(), ["notfixed"]);
  assert.equal(app.state().wrongbook[id].correctAfterWrong, 2);
});

// Old backups lack needsCorrection. Only a later scored correct answer proves order.
for (const [label, lastCorrect, lastPracticedAt, expected] of [
  ["later correct", true, 30, false],
  ["later wrong", false, 30, true],
  ["unscored", null, 30, true],
  ["same timestamp", true, 20, true],
  ["wrong after last practice", true, 10, true],
  ["missing practice", undefined, 0, true],
]) {
  test(`legacy ${label} via import and existing browser storage`, () => {
    const old = app.emptyState();
    old.bankId = "academic-english-1";
    old.wrongbook[id] = { questionId: id, wrongCount: 2, correctAfterWrong: 1, firstWrongAt: 5, lastWrongAt: 20, mastered: false };
    old.wrongbook.unrelated = null; // A partial entry must not erase the rest of the backup.
    if (lastCorrect !== undefined) {
      old.practice.records[id] = { questionId: id, attempts: 3, correctCount: 1, wrongCount: 2,
        lastAnswer: ["B"], lastCorrect, lastPracticedAt, mastered: false };
    }
    old.exams = [{ id: "historical", questionIds: [], correctCount: 37, total: 60, submittedAt: 2 }];
    old.archivedBanks.previous = { bankId: "previous", bankVersion: 1, archivedAt: 4, practice: old.practice, wrongbook: old.wrongbook };
    for (const viaImport of [false, true]) {
      if (viaImport) assert.ok(app.importBackup(JSON.stringify({ state: old })).ok);
      else mem.set(app.STORAGE_KEY, JSON.stringify(old));
      app.reloadState();
      assert.equal(groups().includes("notfixed"), expected);
      answer(null);
      assert.equal(groups().includes("notfixed"), expected);
      const saved = JSON.parse(app.exportBackup()).state;
      assert.equal(saved.wrongbook[id].correctAfterWrong, 1);
      assert.equal(saved.wrongbook[id].wrongCount, 2);
      assert.deepEqual(saved.exams, old.exams);
      assert.deepEqual(saved.archivedBanks, old.archivedBanks);
    }
  });
}

test("paper import reopens corrected and archived items without counting repeat imports", () => {
  assert.deepEqual(app.addWrongQuestionIds([id]), { added: 1, existed: 0 });
  assert.deepEqual(groups(), ["notfixed"]);
  answer(true);
  app.archiveWrong(id);
  assert.deepEqual(app.addWrongQuestionIds([id, id]), { added: 0, existed: 2 });
  app.reloadState();
  assert.deepEqual(app.archivedWrongIds(), []);
  assert.deepEqual(groups(), ["notfixed"]);
  const w = app.state().wrongbook[id];
  assert.deepEqual([w.wrongCount, w.correctAfterWrong, app.state().practice.records[id].attempts], [1, 1, 1]);
});

test("foreign and unidentifiable backups leave saved and in-memory English history intact", () => {
  answer(false);
  const original = JSON.stringify(app.state());
  const stored = mem.get(app.STORAGE_KEY);
  for (const foreign of [
    { app: "chem-quiz", state: app.emptyState() },
    { ...app.emptyState(), bankId: "chem-500" },
    { app: "english-quiz", state: { ...app.emptyState(), bankId: "chem-250" } },
    app.emptyState(),
  ]) {
    assert.equal(app.importBackup(JSON.stringify(foreign)).ok, false);
    assert.equal(JSON.stringify(app.state()), original);
    assert.equal(mem.get(app.STORAGE_KEY), stored);
  }
});

test("legacy raw English progress without a bank label survives the next bank load", () => {
  const old = app.emptyState();
  old.practice.lastQuestionId = "E1-003";
  old.practice.lastIndex = 2;
  assert.ok(app.importBackup(JSON.stringify(old)).ok);
  app.reloadState();
  app.switchBank("academic-english-1", 1);
  assert.equal(app.state().practice.lastQuestionId, "E1-003");
  assert.equal(app.state().practice.lastIndex, 2);
});

test("exam draw reaches every ordered pair and rejects the incomplete range", () => {
  const pool = ["a", "b", "c"];
  const pairs = new Set();
  for (let first = 0; first < 3; first++) {
    for (let second = 0; second < 2; second++) {
      const pair = app.drawExam(pool, 2, words => words.set([first, second]));
      assert.notEqual(pair[0], pair[1]);
      pairs.add(pair.join(""));
    }
  }
  assert.equal(pairs.size, 6);
  const batches = [[0xffffffff, 2], [1, 0]];
  assert.deepEqual(app.drawExam(pool, 2, words => words.set(batches.shift())), ["c", "a"]);
  assert.deepEqual(pool, ["a", "b", "c"]);
  assert.deepEqual(app.drawExam([], 60), []);
  assert.deepEqual(new Set(app.drawExam(["a", "a", "b"], 60)), new Set(["a", "b"]));
});
