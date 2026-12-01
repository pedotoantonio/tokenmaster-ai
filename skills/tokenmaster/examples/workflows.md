# Example workflows

**Find code without reading files**

    tm index search "retry backoff"      # ranked files with matching symbols/lines
    tm index symbol parse_config         # definition with line range
    tm index outline src/server.py       # symbols + ranges, then Read with offset/limit

**A long test run was summarised**

    [tokenmaster: 1840->96 lines, ~21000->1100 tokens (est.) | full output: tm raw 12]
    tm raw 12 --grep "test_login"        # only the lines needed

**Keep durable knowledge**

    tm memory add convention "API errors" "Handlers return problem+json; never raise through the router" --refs src/api/errors.py
    tm memory search "error handling"
    tm memory verify                     # entries whose referenced files changed

**Long task across compactions**

    tm plan new "Migrate auth to OIDC"
    tm plan add "Add OIDC client" --files src/auth/oidc.py
    tm plan add "Switch login route" --after 1
    tm plan done 1
    tm checkpoint save "client done, route next"
    tm resume                            # compact state block

**Large document**

    tm ctx index docs/spec.md
    tm ctx search "rate limit headers"
    tm ctx get docs/spec.md 120-160
