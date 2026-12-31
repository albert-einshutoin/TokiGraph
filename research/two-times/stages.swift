// Internal component costs and replay checks on the same generated requests.
import Foundation

@main
struct Stages {
    typealias Q = EvidenceQuery

    static func mustReject(_ output: Q.Output, _ input: Q.Input) throws {
        do {
            try Q.verify(output, for: input)
            fatalError("accepted a changed result")
        } catch ProductFailure.denied {}
    }

    static func main() throws {
        while let first = readLine(), let second = readLine() {
            let frames = [Data(first.utf8), Data(second.utf8)]
            let inputs = try frames.map { try ProductWire.decode(ProductWire.Request<Q.Input>.self, from: $0).input }
            let expected = try inputs.map { try Q.evaluate($0) }
            for (q, o) in zip(inputs, expected) {
                var changed = o
                changed.bindings.removeLast()
                try mustReject(changed, q)
                changed = o
                changed.bindings[0].evidenceRefs[0] = "wrong"
                try mustReject(changed, q)
                changed = o
                changed.coverage = "unknown"
                changed.reason = "restricted"
                try mustReject(changed, q)
                if o.bindings.count > 1 {
                    changed = o
                    changed.bindings.reverse()
                    try mustReject(changed, q)
                }
            }
            for i in 0..<27 {
                let start = DispatchTime.now().uptimeNanoseconds
                for q in inputs { try Q.validateInput(q) }
                let validated = DispatchTime.now().uptimeNanoseconds
                let outputs = try inputs.map { try Q.evaluate($0) }
                let evaluated = DispatchTime.now().uptimeNanoseconds
                for j in inputs.indices { try Q.verify(outputs[j], for: inputs[j]) }
                let verified = DispatchTime.now().uptimeNanoseconds
                let replies = frames.map(Product.respond)
                let end = DispatchTime.now().uptimeNanoseconds
                precondition(outputs == expected)
                for j in replies.indices {
                    let reply = try ProductWire.decode(ProductWire.Response<Q.Output>.self, from: replies[j])
                    precondition(reply.output == expected[j])
                }
                if i >= 3 { print(validated-start, evaluated-validated, verified-evaluated, end-verified) }
            }
        }
    }
}
