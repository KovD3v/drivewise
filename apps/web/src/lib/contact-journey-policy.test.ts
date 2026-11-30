import { expect, it } from "vitest";
import { contactMessagePreview, contactTicketRows, maskContactEmail, CONTACT_STAMP_MS } from "./contact-journey-policy";
it("masks the reply email without claiming it was verified", () => {
  expect(maskContactEmail("mario@esempio.it")).toBe("m•••@esempio.it");
  expect(maskContactEmail("mario")).toBe("");
});
it("limits the message preview to the first 60 characters", () => {
  expect(contactMessagePreview("a".repeat(61))).toBe(`${"a".repeat(60)}…`);
  expect(contactMessagePreview("Una domanda")).toBe("Una domanda");
});
it("includes only extras for the selected reason", () => {
  const values = { name: "Mario Test", company: "Azienda", publication: "Testata" };
  expect(contactTicketRows("Partnership", values, "Collaborazione", "Accesso").map(r => r.id)).toEqual(["reason", "name", "email", "message", "company", "siteUrl", "collaboration"]);
  expect(contactTicketRows("Domanda generale", values, "Collaborazione", "Accesso").map(r => r.id)).toEqual(["reason", "name", "email", "message"]);
});
it("uses a 300 millisecond confirmation stamp before the receipt", () => {
  expect(CONTACT_STAMP_MS).toBe(300);
});