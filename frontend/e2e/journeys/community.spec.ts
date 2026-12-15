import { expect, test } from "@playwright/test";

import { newSession, signUp, uniqueEmail } from "./helpers";

/**
 * Community and messages against the real backend: one driver asks a question,
 * another answers it and then writes to the author privately; the author replies.
 */
test("drivers help each other in the community and continue in messages", async ({ browser }) => {
  test.setTimeout(90_000);
  const asker = await newSession(browser);
  const helper = await newSession(browser);
  const title = `Which brake fluid for a Corolla? ${Date.now().toString(36)}`;

  // Asker: posts a question.
  await signUp(asker, "Nigar Hasanova", uniqueEmail("asker"));
  await asker.goto("/community");
  await asker.getByRole("button", { name: "Ask a question" }).click();
  const draft = asker.getByRole("dialog");
  await draft.getByLabel("Topic").selectOption({ index: 1 });
  await draft.getByLabel("Title").fill(title);
  await draft.getByLabel("Your question or advice").fill("The pedal feels soft. Is DOT 4 fine for a 2016 Corolla?");
  await draft.getByRole("button", { name: "Post" }).click();
  await expect(asker.getByRole("heading", { level: 1, name: title })).toBeVisible();

  // Helper: finds the question, comments, and messages the author.
  await signUp(helper, "Rashad Guliyev", uniqueEmail("helper"));
  await helper.goto("/community");
  await helper.getByRole("link", { name: title }).click();
  await helper.getByLabel("Your comment").fill("DOT 4 is fine. Bleed the brakes after changing it.");
  await helper.getByRole("button", { name: "Comment", exact: true }).click();
  await expect(helper.getByRole("article", { name: /^Comment by Rashad/ })).toContainText("DOT 4 is fine.");
  await helper.getByRole("button", { name: /^Message Nigar/ }).click();
  await expect(helper).toHaveURL(/\/messages\//);
  await helper.getByLabel("Your message").fill("Happy to show you how to bleed them, if you like.");
  await helper.getByRole("button", { name: "Send" }).click();
  await expect(helper.getByRole("list", { name: "Messages" })).toContainText("Happy to show you how to bleed them");

  // Asker: sees the comment and the message, and replies.
  await asker.reload();
  await expect(asker.getByText("DOT 4 is fine. Bleed the brakes after changing it.")).toBeVisible();
  await asker.goto("/messages");
  await asker.getByRole("link", { name: /Rashad/ }).first().click();
  await expect(asker.getByRole("list", { name: "Messages" })).toContainText("Happy to show you how to bleed them");
  await asker.getByLabel("Your message").fill("Yes please, thank you!");
  await asker.getByRole("button", { name: "Send" }).click();

  // Helper: gets the reply.
  await helper.reload();
  await expect(helper.getByRole("list", { name: "Messages" })).toContainText("Yes please, thank you!");
});
