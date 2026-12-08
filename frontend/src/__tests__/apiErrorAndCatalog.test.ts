import { describe, expect, it } from "vitest";
import { ApiError, parseProblemDetails } from "../shared/api/client";

describe("RFC 7807 ProblemDetails parsing", () => {
  it("parses structured ProblemDetails responses cleanly", () => {
    const err = parseProblemDetails(
      {
        type: "https://nexora.local/errors/forbidden",
        title: "Forbidden",
        status: 403,
        detail: "Role 'VIEWER' does not hold required permission 'vault:manage'.",
        correlation_id: "req_abc123",
      },
      403
    );
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(403);
    expect(err.message).toContain("vault:manage");
    expect(err.correlationId).toBe("req_abc123");
  });

  it("falls back safely when payload is not JSON ProblemDetails", () => {
    const err = parseProblemDetails(null, 502);
    expect(err.status).toBe(502);
    expect(err.message).toContain("502");
  });
});
