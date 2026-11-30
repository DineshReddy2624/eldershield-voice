import { describe, expect, it } from "vitest";
import { formatCheckinDisplay } from "../lib/checkinDisplay";

describe("CheckinStatusCard display states", () => {
  it("renders SAFE, HELP REQUESTED, MISSED CHECK-IN, and AWAITING CHECK-IN accurately", () => {
    expect(
      formatCheckinDisplay({
        id: 1,
        elder_id: 1,
        status: "SAFE",
        status_label: "Safe",
      }).label
    ).toBe("SAFE");

    expect(
      formatCheckinDisplay({
        id: 2,
        elder_id: 1,
        status: "UNCONFIRMED",
        status_label: "Safety could not be confirmed",
        help_requested: true,
      }).label
    ).toBe("HELP REQUESTED");

    expect(
      formatCheckinDisplay({
        id: 3,
        elder_id: 1,
        status: "UNCONFIRMED",
        status_label: "Safety could not be confirmed",
        help_requested: false,
      }).label
    ).toBe("MISSED CHECK-IN");

    expect(
      formatCheckinDisplay({
        id: null,
        elder_id: 1,
        status: "PENDING",
        status_label: "Pending",
      }).label
    ).toBe("AWAITING CHECK-IN");
  });
});
