// tsc checks that the server's answers for examples/shop have the shapes the viewer's types
// give them (ADR 0043). pytest keeps tests/golden/shop-answers.json equal to what the server
// says, so a field renamed in Python fails `npm run typecheck:js` here until
// src/archview/ui/types.d.ts is changed to match. Nothing runs this file.

/** @import { ProjectSummary, Report, Source, Tree, View } from "../../src/archview/ui/types" */

import answers from "../golden/shop-answers.json" with { type: "json" };

// A JSON file gives every string the type `string`, so a field such as `kind`, which the
// types narrow to a few words, is widened here to match.
/**
 * @template T
 * @typedef {T extends string ? string : T extends (infer U)[] ? AsJson<U>[] : T extends object ? { [K in keyof T]: AsJson<T[K]> } : T} AsJson
 */

/** @typedef {typeof answers} Answers */

/**
 * Every answer of a kind, by the endpoint its key starts with.
 * @template {string} P
 * @template T
 * @typedef {{ [K in keyof Answers as K extends `${P}?${string}` ? K : never]: AsJson<T> }} Each
 */

/**
 * @type {{ project: AsJson<ProjectSummary>, check: AsJson<Report> }
 *   & Each<"view", View> & Each<"tree", Tree> & Each<"source", Source>}
 */
export const shapes = answers;
