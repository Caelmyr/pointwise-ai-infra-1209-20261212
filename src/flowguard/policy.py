"""Fixed business policy for mixed cooling-loop evidence.

The adoption policy is a property of this workbench build, not of an
individual request.  Callers receive the adopted policy in status and work
orders but cannot select another one through request fields.
"""

ADOPTION_POLICY = "header-release"
ADOPTION_POLICIES = ("header-release", "zone-partition")
