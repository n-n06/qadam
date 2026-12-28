import assert from "node:assert/strict";
import { test } from "node:test";
import { deliverableLabel, isLink } from "../src/deliverable.js";

test("only an http(s) address is a link", () => {
  assert.equal(isLink("https://github.com/n-n06/qadam/pull/6"), true);
  assert.equal(isLink("http://example.com"), true);
  for (const value of ["javascript:alert(1)", "data:text/html,x", "github.com/x", "", null, undefined, 42]) {
    assert.equal(isLink(value), false, String(value));
  }
});

test("a pull request and a commit are named by their number", () => {
  assert.equal(deliverableLabel("https://github.com/n-n06/qadam/pull/6"), "PR #6");
  assert.equal(deliverableLabel("https://github.com/n-n06/qadam/pull/12/files"), "PR #12");
  assert.equal(
    deliverableLabel("https://github.com/n-n06/qadam/commit/ae6fc4ff95f2a1f613ce125ba5a4f9654e9f7f73"),
    "Коммит ae6fc4f",
  );
  assert.equal(deliverableLabel("https://github.com/n-n06/qadam"), "github.com");
});

test("documents are named by their service", () => {
  assert.equal(deliverableLabel("https://docs.google.com/document/d/abc/edit"), "Google Docs");
  assert.equal(deliverableLabel("https://docs.google.com/spreadsheets/d/abc"), "Google Sheets");
  assert.equal(deliverableLabel("https://docs.google.com/presentation/d/abc"), "Google Slides");
  assert.equal(deliverableLabel("https://drive.google.com/file/d/abc/view"), "Google Drive");
  assert.equal(deliverableLabel("https://www.figma.com/design/abc/Qadam"), "Figma");
  assert.equal(deliverableLabel("https://miro.com/app/board/abc"), "Miro");
  assert.equal(deliverableLabel("https://www.kbtu.kz/page"), "kbtu.kz");
});

test("no label for something that is not a link", () => {
  assert.equal(deliverableLabel("javascript:alert(1)"), null);
  assert.equal(deliverableLabel(null), null);
});
