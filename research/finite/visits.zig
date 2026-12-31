// Same 256 event sequences and 25 budgets as visits.blood.
const std = @import("std");

fn verdict(code: usize, fuel: usize, cap: usize) usize {
    var left = fuel;
    var hits: usize = 0;
    var stop: usize = 0;
    var rest = code;
    while (rest != 0) : (rest /= 4) {
        const event = rest % 4;
        if (event == 0) continue;
        if (left == 0) {
            stop = 2;
            break;
        }
        left -= 1;
        if (event == 3) {
            stop = 1;
            break;
        }
        if (event == 2) {
            if (hits == cap) {
                stop = 3;
                break;
            }
            hits += 1;
        }
    }
    return (stop * 5 + left) * 5 + hits;
}

pub fn main() !void {
    var buffer: [4096]u8 = undefined;
    var out = std.fs.File.stdout().writer(&buffer);
    for (0..6400) |i| {
        try out.interface.print("{d}\n", .{verdict(i / 25, i / 5 % 5, i % 5)});
    }
    try out.interface.flush();
}
