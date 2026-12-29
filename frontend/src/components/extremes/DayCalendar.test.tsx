import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, it } from "vitest";

import DayCalendar from "./DayCalendar";
import { asQuery, initialDraft } from "./model";

function LeapCalendar() {
  const [index, setIndex] = useState(0);
  const days = ["2024-02-28", "2024-02-29", "2024-03-01"].map((day, i) => ({
    day, value: [0, 10, null][i], source_value: [0, 10, null][i], source_missing: i === 2,
    missing_reason: null, interpretation: null, raw_field: null, quality_status: null, source_index: null,
  }));
  return <DayCalendar days={days} query={asQuery(initialDraft(null))} unit="mm" index={index} setIndex={setIndex} />;
}

it("moves keyboard focus through leap day and into the next month without filling gaps", async () => {
  const user = userEvent.setup();
  render(<LeapCalendar />);
  await user.click(screen.getByText("Kalendarz · luty 2024"));
  const dry = await screen.findByRole("button", { name: /28.02.2024 · 0 mm/ });
  expect(dry).toHaveAttribute("tabindex", "0");
  dry.focus();
  await user.keyboard("{ArrowRight}");
  expect(screen.getByRole("button", { name: /29.02.2024 · 10 mm, spełnia próg/ })).toHaveFocus();
  await user.keyboard("{ArrowRight}");
  expect(screen.getByRole("button", { name: /01.03.2024 · brak danych/ })).toHaveFocus();
  expect(screen.getByText("Kalendarz · marzec 2024")).toBeVisible();
  await user.keyboard("{ArrowLeft}");
  expect(screen.getByRole("button", { name: /29.02.2024/ })).toHaveFocus();
});
