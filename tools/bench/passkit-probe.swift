// SPDX-License-Identifier: BSD-3-Clause
// E-1 timing probe: how long PassKit's Apple Pay availability check takes (it reaches passd -> libAppleSSE).
// Build once:  swiftc tools/bench/passkit-probe.swift -o "$TMPDIR/passkit-probe"
// Run in the logged-in GUI session (passd is a per-user agent), twice: cold (passd not running), then warm.
// Prints "<canMakePayments> <seconds>". Read-only: it asks a question and changes nothing.
import Foundation
import PassKit

let start = Date()
let ok = PKPaymentAuthorizationController.canMakePayments()
print(ok, String(format: "%.3f", Date().timeIntervalSince(start)))
