// pvpc screen helper. Build: swiftc -O helper.swift -o helper
//   helper win [owner [all]] -> "<id> <x> <y> <w> <h>" of the iPhone Mirroring (or owner's) window (points)
//   helper ocr <png>    -> one line per text: "<x> <y> <w> <h>\t<text>" (0-1 fractions, top-left origin)
//   helper ocrd         -> the same for each png path read from stdin, each answer ended by a "." line
//                          A line "capture <png>" saves the iPhone Mirroring window there instead (at 406 x 890): "<x> <y> <w> <h>", or "no"
//                          A line "fit <png>" makes that png the same size and colors, in place: "ok" or "no"
//   helper mouse        -> "<x> <y>" cursor position in points (top-left origin)
//   helper front        -> name of the frontmost app
//   (click, scroll and drag put the pointer back where it was afterwards, unless the user has moved it)
//   helper click <x> <y> <hold_ms>              glide the cursor there, press, hold, release (points)
//   helper scroll <x> <y> <dy> <steps>          scroll wheel at a spot; dy < 0 scrolls the list down
//   helper drag <x1> <y1> <x2> <y2> <ms>        press, move, release
//   helper key <name> [cmd]                     one key: a-z 0-9 space + delete return; "cmd" holds command
//   helper type <text> <shift_ms> <hold_ms> <gap_ms>  type text (US layout), one Shift over a run of shifted keys
import AppKit
import ObjectiveC
import Vision

let args = CommandLine.arguments

func post(_ e: CGEvent?) { e?.post(tap: .cghidEventTap) }

func mouse(_ t: CGEventType, _ p: CGPoint) {
    post(CGEvent(mouseEventSource: nil, mouseType: t, mouseCursorPosition: p, mouseButton: .left))
}

func nap(_ ms: Double) { usleep(useconds_t(max(ms, 0) * 1000)) }

// cursor slides to p in a few uneven steps instead of teleporting
func glide(to p: CGPoint, _ drag: Bool = false) {
    let a = CGEvent(source: nil)!.location
    let n = Int.random(in: 5...10)
    for i in 1...n {
        let f = Double(i) / Double(n), e = f * f * (3 - 2 * f)
        let q = CGPoint(x: a.x + (p.x - a.x) * e + (i < n ? Double.random(in: -1.5...1.5) : 0),
                        y: a.y + (p.y - a.y) * e + (i < n ? Double.random(in: -1.5...1.5) : 0))
        mouse(drag ? .leftMouseDragged : .mouseMoved, q)
        nap(Double.random(in: 6...15))
    }
}

// the pointer back where the user left it. Not if it isn't where the script left it: then the user has it
func putBack(_ start: CGPoint, from p: CGPoint) {
    nap(Double.random(in: 20...40))  // the release lands in the window first
    let now = CGEvent(source: nil)!.location
    if abs(now.x - p.x) < 2 && abs(now.y - p.y) < 2 { mouse(.mouseMoved, start) }
}

let KEYS: [Character: (CGKeyCode, Bool)] = {
    var k: [Character: (CGKeyCode, Bool)] = [:]
    let plain: [(Character, CGKeyCode)] = [("a", 0), ("s", 1), ("d", 2), ("f", 3), ("h", 4), ("g", 5), ("z", 6), ("x", 7),
        ("c", 8), ("v", 9), ("b", 11), ("q", 12), ("w", 13), ("e", 14), ("r", 15), ("y", 16), ("t", 17), ("1", 18),
        ("2", 19), ("3", 20), ("4", 21), ("6", 22), ("5", 23), ("=", 24), ("9", 25), ("7", 26), ("-", 27), ("8", 28),
        ("0", 29), ("o", 31), ("u", 32), ("i", 34), ("p", 35), ("l", 37), ("j", 38), ("k", 40), ("n", 45), ("m", 46),
        (" ", 49)]
    for (c, code) in plain {
        k[c] = (code, false)
        if c.isLetter { k[Character(c.uppercased())] = (code, true) }
    }
    k["+"] = (24, true)
    k["/"] = (44, false)
    k["*"] = (28, true)
    k["^"] = (22, true)
    k["&"] = (26, true)
    k["!"] = (18, true)
    k["#"] = (20, true)
    k["@"] = (19, true)
    k["?"] = (44, true)
    k["$"] = (21, true)
    k[":"] = (41, true)
    k[";"] = (41, false)
    k[","] = (43, false)
    k["."] = (47, false)
    return k
}()

func press(_ code: CGKeyCode, _ flags: CGEventFlags) {
    // hold real modifier keys: Mirroring ignores the flag alone (cmd+a came through as a plain "a")
    let mods: [(CGEventFlags, CGKeyCode)] = [(.maskCommand, 55), (.maskShift, 56)].filter { flags.contains($0.0) }
    var held: CGEventFlags = []
    for (f, m) in mods {
        held.insert(f)
        let e = CGEvent(keyboardEventSource: nil, virtualKey: m, keyDown: true)
        e?.flags = held
        post(e)
        nap(Double.random(in: 120...180))  // shorter and Mirroring sometimes drops the shift: "#" came out "3"
    }
    defer {
        for (f, m) in mods.reversed() {
            nap(Double.random(in: 120...180))  // shorter and Mirroring sometimes drops the shift: "#" came out "3"
            held.remove(f)
            let e = CGEvent(keyboardEventSource: nil, virtualKey: m, keyDown: false)
            e?.flags = held
            post(e)
        }
    }
    let d = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: true)
    let u = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: false)
    d?.flags = flags
    u?.flags = flags
    post(d)
    nap(Double.random(in: 5...15))
    post(u)
}

// the window's picture from inside the kept-running helper: about 40 ms, where `helper win` + screencapture take 260.
// The call is gone from Apple's headers, so look it up. "no" sends the caller to screencapture, which also says why
typealias WindowImage = @convention(c) (CGRect, UInt32, UInt32, UInt32) -> Unmanaged<CGImage>?
let windowImage: WindowImage? = dlsym(dlopen(nil, RTLD_NOW), "CGWindowListCreateImage").map { unsafeBitCast($0, to: WindowImage.self) }

// every look is saved at the size the scripts measure in (ui.SIZE): the window opens at any size on macOS 27, and
// scaling here costs about a millisecond, where Python's open, resize and save took 17-29 ms a look
let SIZE = (w: 406, h: 890)

// every look is also saved in one screen's colors, whichever screen the window is on: the LG ULTRAWIDE's, where every
// color check was measured. A capture comes in the colors of its own screen, so on the MacBook's the round buttons'
// teal (32,122,141) read (66,132,150) and no X or menu button was found (cleantrades, 2026-12-15, the LG unplugged).
// sRGB won't do: the LG's own teal comes out (31,134,153). This is the LG's profile, as macOS made it
let LG_ICC = Data(base64Encoded:
    "AAACDGFwcGwEAAAAbW50clJHQiBYWVogB+oADAAOABIACAAmYWNzcEFQUEwAAAAAQVBQTAAAAAAAAAAAAAAAAAAAAAAAAPbWAAEAAAAA0y1hcH" +
    "BsAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAKZGVzYwAAAPwAAAA0Y3BydAAAATAAAABQd3RwdAAAAYAA" +
    "AAAUclhZWgAAAZQAAAAUZ1hZWgAAAagAAAAUYlhZWgAAAbwAAAAUclRSQwAAAdAAAAAQY2hhZAAAAeAAAAAsYlRSQwAAAdAAAAAQZ1RSQwAAAd" +
    "AAAAAQbWx1YwAAAAAAAAABAAAADGVuVVMAAAAYAAAAHABMAEcAIABVAEwAVABSAEEAVwBJAEQARW1sdWMAAAAAAAAAAQAAAAxlblVTAAAANAAA" +
    "ABwAQwBvAHAAeQByAGkAZwBoAHQAIABBAHAAcABsAGUAIABJAG4AYwAuACwAIAAyADAAMgA2WFlaIAAAAAAAAPbWAAEAAAAA0y1YWVogAAAAAA" +
    "AAcBYAADiYAAAB4VhZWiAAAAAAAABf2AAAtx4AAA+OWFlaIAAAAAAAACboAAAQSgAAwb5wYXJhAAAAAAAAAAAAAfYEc2YzMgAAAAAAAQu3AAAF" +
    "lv//81cAAAcpAAD91///+7f///2mAAAD2gAAwPY=")!
let LG = CGColorSpace(iccData: LG_ICC as CFData)!

func inLG(_ img: CGImage) -> Bool {
    guard let icc = img.colorSpace?.copyICCData() as Data? else { return false }
    return icc.dropFirst(128) == LG_ICC.dropFirst(128)  // the first 128 bytes hold the date macOS made it
}

func toSize(_ img: CGImage) -> CGImage {
    let lg = inLG(img)
    if lg && img.width == SIZE.w && img.height == SIZE.h { return img }
    guard let ctx = CGContext(data: nil, width: SIZE.w, height: SIZE.h, bitsPerComponent: 8, bytesPerRow: 0,
                              space: lg ? img.colorSpace! : LG,
                              bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return img }
    ctx.interpolationQuality = .high
    ctx.draw(img, in: CGRect(x: 0, y: 0, width: SIZE.w, height: SIZE.h))
    return ctx.makeImage() ?? img
}

func save(_ img: CGImage, _ path: String) -> Bool {
    guard let out = CGImageDestinationCreateWithURL(URL(fileURLWithPath: path) as CFURL, "public.png" as CFString, 1, nil)
    else { return false }
    CGImageDestinationAddImage(out, toSize(img), nil)
    return CGImageDestinationFinalize(out)
}

// a png screencapture took, made the size and colors of capture()'s, in place
func fit(_ path: String) -> String {
    guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
          let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else { return "no" }
    return save(img, path) ? "ok" : "no"
}

func capture(_ path: String) -> String {
    guard let grab = windowImage, CGPreflightScreenCaptureAccess() else { return "no" }
    let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as! [[String: Any]]
    for w in list where (w[kCGWindowOwnerName as String] as? String) == "iPhone Mirroring" && (w[kCGWindowLayer as String] as? Int) == 0 {
        let b = w[kCGWindowBounds as String] as! [String: Any]
        if (b["Width"] as? Double ?? 0) < 100 || (b["Height"] as? Double ?? 0) < 100 { continue }
        guard let id = w[kCGWindowNumber as String] as? UInt32,
              let img = grab(.null, 8, id, 1 | 8)?.takeRetainedValue()  // only this window, no shadow, best resolution
        else { return "no" }
        return save(img, path) ? "\(b["X"]!) \(b["Y"]!) \(b["Width"]!) \(b["Height"]!)" : "no"
    }
    return "no"
}

func onCPU(_ req: VNRequest) {
    if let cpu = (try? req.supportedComputeStageDevices)?[.main]?.first(where: { if case .cpu = $0 { return true }; return false }) {
        req.setComputeDevice(cpu, for: .main)
    }
}

// Vision's newest reader finds each line's way up on its own, whatever orientation it is told (.up below), and now
// and then takes a line of the phone's screen as upside down: '96 HD' read 'аH 96', CP634 'Е9d', 'XXS' 'SXX',
// 'Yungoos' 'soosun' (2026-11 to 12-07, Pixel and iPhone; 541 lines in the kept pngs). The game never draws text
// upside down, and the line says how it was read: its top-left corner lies right of its top-right one. So every
// such line is read again from a 3x crop of its own box; a line the crop reads upside down too is read from the
// crop turned over (then Vision's turn is the right way up). A line no read gets right way up is dropped: a missing
// line looks again, a turned one was trusted
// Since 2026-12-26 that is the backup: noFlip() stops most turns before they happen
// (on stderr, so the run's log shows each one: the scripts read only stdout)
func note(_ s: String) { FileHandle.standardError.write((s + "\n").data(using: .utf8)!) }

// Vision has no setting for "every line is the right way up". Inside, its reader (Apple's private TextRecognition
// framework) guesses each line's way up, then turns a line over with rotate180 before reading it. Here that step does
// nothing, in this process only, so the line is read as it stands. 300 kept pngs, 2026-12-25: 39 upside-down lines ->
// 2 (the ♀ sign and a stray 'N>'), 59 more lines read, 1 of 5,029 good lines worse. A macOS update can rename the
// step: then this says so once and changes nothing, and the lines are read again as before.
// POGO_OCR_FLIP=1 leaves the step on (to compare)
func noFlip() {
    if ProcessInfo.processInfo.environment["POGO_OCR_FLIP"] != nil { return }
    dlopen("/System/Library/PrivateFrameworks/TextRecognition.framework/TextRecognition", RTLD_NOW)
    guard let c = objc_getClass("CRMutableDetectedLineRegion") as? AnyClass,
          let m = class_getInstanceMethod(c, NSSelectorFromString("rotate180")),
          let t = method_getTypeEncoding(m), String(cString: t) == "v16@0:8"  // takes nothing, gives nothing back
    else { return note("ocr: Vision's rotate180 step isn't there (a macOS update?): lines may read upside down, and are read again") }
    let nothing: @convention(block) (AnyObject) -> Void = { _ in }
    method_setImplementation(m, imp_implementationWithBlock(nothing))
}

func upsideDown(_ o: VNRecognizedTextObservation) -> Bool { o.topRight.x < o.topLeft.x }

func scaled(_ img: CGImage, _ k: Int, turned: Bool = false) -> CGImage? {
    let w = img.width * k, h = img.height * k
    guard let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                              space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
    else { return nil }
    ctx.interpolationQuality = .high
    if turned { ctx.translateBy(x: CGFloat(w), y: CGFloat(h)); ctx.rotate(by: .pi) }
    ctx.draw(img, in: CGRect(x: 0, y: 0, width: w, height: h))
    return ctx.makeImage()
}

// what a line read upside down turned out to say, by its crop's place and exact pixels: scripts look at one screen many
// times, and 2,607 of 2,868 re-reads in the run logs said what an earlier one had (2026-12-15). One changed pixel, and
// it's read again, so this never gives an answer a fresh read of the same pixels wouldn't. Only "ocrd" lives long
// enough to use it
var readBefore: [Data: [String]] = [:]
func memoryKey(_ rect: CGRect, _ W: CGFloat, _ H: CGFloat, _ crop: CGImage) -> Data? {
    guard let d = scaled(crop, 1)?.dataProvider?.data as Data? else { return nil }
    return Data("\(rect) \(W) \(H) ".utf8) + d
}

func ocr(_ path: String) -> [String] {
    guard let img = NSImage(contentsOf: URL(fileURLWithPath: path)) else { return [] }
    var r = NSRect(origin: .zero, size: img.size)
    guard let cg = img.cgImage(forProposedRect: &r, context: nil, hints: nil) else { return [] }
    func read(_ rev: Int?, _ cg: CGImage) -> [VNRecognizedTextObservation] {
        let req = VNRecognizeTextRequest()
        req.recognitionLevel = .accurate
        req.usesLanguageCorrection = false
        if let r = rev { req.revision = r }
        if ProcessInfo.processInfo.environment["POGO_OCR_CPU"] != nil { onCPU(req) }  // to test the CPU path
        do {
            try VNImageRequestHandler(cgImage: cg, orientation: .up).perform([req])
        } catch {
            // the Neural Engine path sometimes fails for minutes ("e5rtError ... precompiled_compute_operation",
            // 2026-12-01 and twice 2026-12-02: every read crashed, killing the run). The same read on the CPU
            // skips it. If that fails too, stop loudly: an empty read would look like a blank screen.
            FileHandle.standardError.write("ocr: \(error); reading again on the CPU\n".data(using: .utf8)!)
            onCPU(req)
            do {
                try VNImageRequestHandler(cgImage: cg, orientation: .up).perform([req])
            } catch {
                FileHandle.standardError.write("ocr on the CPU failed too: \(error)\n".data(using: .utf8)!)
                exit(1)
            }
        }
        return req.results ?? []
    }
    // the phone clock sits top-left on every screen. A page of same-looking names ("96 HA" x 12) can make the
    // newest reader think the image is upside down and read it all backwards; then the clock is gone.
    let clock = try! NSRegularExpression(pattern: "\\d:\\d\\d")
    func hasClock(_ os: [VNRecognizedTextObservation]) -> Bool {
        os.contains { o in
            let s = o.topCandidates(1).first?.string ?? ""
            return 1 - o.boundingBox.maxY < 0.1 && clock.firstMatch(in: s, range: NSRange(s.startIndex..., in: s)) != nil
        }
    }
    // the Android clock is white on a light screen and often unread: then count right-way-up 'CP 123's and the
    // search screens' headings too (without those, every search look was read twice: ~0.4 s more)
    func score(_ os: [VNRecognizedTextObservation]) -> Int {
        (hasClock(os) ? 100 : 0) + os.filter { o in
            let u = (o.topCandidates(1).first?.string ?? "").uppercased()
            return ["CP", "DONE", "SEARCH", "TRANSFER", "THIS TAG", "POKÉMON", "EGGS", "FAVORITE", "SELECT ALL"].contains { u.contains($0) }
        }.count
    }
    var obs = read(nil, cg)
    if !hasClock(obs) && score(obs) == 0 {  // a right-way-up read with a CP in it is fine: skip the 2nd read
        let old = read(VNRecognizeTextRequestRevision2, cg)
        if score(old) > score(obs) { obs = old }
    }
    let W = CGFloat(cg.width), H = CGFloat(cg.height)
    // boxes as fractions of the png, top-down: x, y, w, h
    func line(_ b: CGRect, _ s: String) -> String {
        String(format: "%.4f %.4f %.4f %.4f\t", b.minX, b.minY, b.width, b.height) + s
    }
    func box(_ o: VNRecognizedTextObservation) -> CGRect {
        let b = o.boundingBox
        return CGRect(x: b.minX, y: 1 - b.maxY, width: b.width, height: b.height)
    }
    // one upside-down line read again: its box with some room, 3x. The crop's lines whose middle sits in the box
    func again(_ o: VNRecognizedTextObservation) -> [String] {
        let b = box(o), px = b.width * 0.15 + 0.01, py = b.height * 0.5
        let rect = CGRect(x: max(0, b.minX - px) * W, y: max(0, b.minY - py) * H,
                          width: min(1, b.width + 2 * px) * W, height: min(1, b.height + 2 * py) * H).integral
            .intersection(CGRect(x: 0, y: 0, width: W, height: H))
        let said = "'" + (o.topCandidates(1).first?.string ?? "") + "'"
        guard let crop = cg.cropping(to: rect) else { return [] }
        let key = memoryKey(rect, W, H, crop)
        if let key, let got = readBefore[key] {
            note("ocr: a line read upside down, same as before: \(said) -> \(got.map { $0.split(separator: "\t").last ?? "" })")
            return got
        }
        func keep(_ got: [String]) -> [String] {
            if readBefore.count >= 300 { readBefore.removeAll() }  // (a crop is 10-100 KB)
            if let key { readBefore[key] = got }
            return got
        }
        for turned in [false, true] {
            guard let big = scaled(crop, 3, turned: turned) else { continue }
            // turned over, the crop's text is upside down: the lines Vision turns back are the right way up
            let got = read(nil, big).compactMap { c -> String? in
                guard upsideDown(c) == turned else { return nil }
                var cb = box(c)
                if turned { cb = CGRect(x: 1 - cb.maxX, y: 1 - cb.maxY, width: cb.width, height: cb.height) }
                let f = CGRect(x: (rect.minX + cb.minX * rect.width) / W, y: (rect.minY + cb.minY * rect.height) / H,
                               width: cb.width * rect.width / W, height: cb.height * rect.height / H)
                return b.contains(CGPoint(x: f.midX, y: f.midY)) ? line(f, c.topCandidates(1).first?.string ?? "") : nil
            }
            if !got.isEmpty {
                note("ocr: a line read upside down, read again: \(said) -> \(got.map { $0.split(separator: "\t").last ?? "" })")
                return keep(got)
            }
        }
        note("ocr: a line read upside down, dropped: \(said)")
        return keep([])
    }
    // a friend's page, often turned over: the five hearts ('< 00000'; /gift reads them off the picture) and the XP
    // ('dX 6588', which no script reads). Reading them again took two more reads a look (0.30 -> 0.09 s without them,
    // and a /gift run had 200 of its 307 looks at 0.3 s or more, 2026-12-15): kept as they are
    func unneeded(_ o: VNRecognizedTextObservation) -> Bool {
        (o.topCandidates(1).first?.string ?? "")
            .range(of: "^[<>‹› ]*[0Oo•]{4,}[<>‹› ]*$|^dX ?[0-9A-Za-z.,]{3,}$", options: .regularExpression) != nil
    }
    // the ♀ sign on a Pokémon's page reads upside down as '+C' ('+O', '+Ю'), and no read of it ever came right (38 of 38, 2026-12-15).
    // No script reads the sign (gender comes from the search terms male and female): dropped with no re-read. The ♂
    // sign never read upside down in the 6,121 kept pngs, so it has no pattern here
    func genderSign(_ o: VNRecognizedTextObservation) -> Bool {
        (o.topCandidates(1).first?.string ?? "").range(of: "^\\+ ?[CСOОЮ]$", options: .regularExpression) != nil
    }
    // the phone's battery, top right ('100' as 'OOT', 'COL S', 'OO S110'): no script reads it off the screen, and a
    // /gift on the iPhone read it again look after look (2026-12-15). Dropped with no re-read. Only the strip over the
    // EGGS tab (its middle is 0.084 down or lower), out to the right edge and short: a scrolled page's HEIGHT (it ends
    // before 0.88) or candy name can be up there. A nickname '100' sits mid-page, and is read again
    func battery(_ o: VNRecognizedTextObservation) -> Bool {
        let b = box(o), s = o.topCandidates(1).first?.string ?? ""
        return b.minX > 0.65 && b.maxX > 0.88 && b.midY < 0.08 && s.filter { $0.isLetter || $0.isNumber }.count <= 8
    }
    return obs.filter { !(upsideDown($0) && (genderSign($0) || battery($0))) }.flatMap { o in upsideDown(o) && !unneeded(o) ? again(o) : [line(box(o), o.topCandidates(1).first?.string ?? "")] }
}

func pt(_ i: Int) -> CGPoint { CGPoint(x: Double(args[i])!, y: Double(args[i + 1])!) }
switch args.count > 1 ? args[1] : "" {
case "win":
    // optional: another app's window (scrcpy for an Android phone); "all" finds it behind other windows or Spaces too
    let owner = args.count > 2 ? args[2] : "iPhone Mirroring"
    let opts: CGWindowListOption = args.count > 3 && args[3] == "all" ? [.excludeDesktopElements] : [.optionOnScreenOnly, .excludeDesktopElements]
    let list = CGWindowListCopyWindowInfo(opts, kCGNullWindowID) as! [[String: Any]]
    for w in list where (w[kCGWindowOwnerName as String] as? String) == owner && (w[kCGWindowLayer as String] as? Int) == 0 {
        let b = w[kCGWindowBounds as String] as! [String: Any]
        if (b["Width"] as? Double ?? 0) < 100 || (b["Height"] as? Double ?? 0) < 100 { continue }  // scrcpy's helper windows and bars
        print(w[kCGWindowNumber as String]!, b["X"]!, b["Y"]!, b["Width"]!, b["Height"]!)
        exit(0)
    }
    exit(1)
case "ocr":
    noFlip()
    for l in ocr(args[2]) { print(l) }
case "ocrd":
    // the same, kept running: one png path per line in, its lines out, then "." alone. Starting a helper
    // and Vision for each read cost ~1 s more than the read itself. Each read in its own autorelease pool: with
    // no run loop nothing else drains one, and every read's images stayed (~2 MB a read: 2.4 GB in one iPhone
    // run, while both phones ran, 2026-11-26). With the pool it stays at ~170 MB
    noFlip()
    setvbuf(stdout, nil, _IOLBF, 0)
    while let path = readLine() {
        autoreleasepool {
            if path.hasPrefix("capture ") {
                print(capture(String(path.dropFirst(8))))
            } else if path.hasPrefix("fit ") {
                print(fit(String(path.dropFirst(4))))
            } else {
                for l in ocr(path) { print(l) }
            }
            print(".")
        }
    }
case "mouse":
    let p = CGEvent(source: nil)!.location
    print(p.x, p.y)
case "front":
    print(NSWorkspace.shared.frontmostApplication?.localizedName ?? "")
case "click":
    let p = pt(2), start = CGEvent(source: nil)!.location
    glide(to: p)
    nap(Double.random(in: 20...60))
    mouse(.leftMouseDown, p)
    nap(Double(args[4])!)
    mouse(.leftMouseUp, p)
    putBack(start, from: p)
case "scroll":
    let p = pt(2), start = CGEvent(source: nil)!.location
    glide(to: p)
    nap(Double.random(in: 60...150))
    let dy = Double(args[4])!, n = Int(args[5])!
    for _ in 0..<n {
        let step = Int32((dy / Double(n)) * Double.random(in: 0.8...1.2))
        post(CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 1, wheel1: step, wheel2: 0, wheel3: 0))
        nap(Double.random(in: 12...30))
    }
    putBack(start, from: p)
case "drag":
    let a = pt(2), b = pt(4), start = CGEvent(source: nil)!.location
    glide(to: a)
    nap(Double.random(in: 40...100))
    mouse(.leftMouseDown, a)
    // short: a long press would start multi-select in the list. An 8th arg holds that long first (a gym's
    // Pokémon behind another one only follows a finger that held still)
    nap(args.count > 7 ? Double(args[7])! : Double.random(in: 20...40))
    let n = 20, ms = Double(args[6])!
    for i in 1...n {
        let f = Double(i) / Double(n), e = f * f * (3 - 2 * f)
        mouse(.leftMouseDragged, CGPoint(x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e))
        nap(ms / Double(n))
    }
    if !(args.count > 8 && args[8] == "fling") {  // a 9th arg "fling": let go while moving, so it glides on
        nap(Double.random(in: 60...120))  // settle before release so it doesn't fling
    }
    mouse(.leftMouseUp, b)
    putBack(start, from: b)
case "key":
    let name = args[2]
    let flags: CGEventFlags = args.count > 3 && args[3] == "cmd" ? .maskCommand : []
    if name == "delete" {
        press(51, flags)
    } else if name == "return" {
        press(36, flags)
    } else if name == "right" {  // (with cmd: the end of the line)
        press(124, flags)
    } else if name == "left" {  // (with cmd: the start of the line)
        press(123, flags)
    } else if let (code, shift) = KEYS[Character(name)] {
        press(code, shift ? flags.union(.maskShift) : flags)
    } else {
        print("unknown key \(name)")
        exit(2)
    }
case "type":  // one Shift held across a run of shifted keys, so "#IVC&!" costs one Shift, not five
    let shiftMs = Double(args[3])!, holdMs = Double(args[4])!, gapMs = Double(args[5])!
    for c in args[2] where KEYS[c] == nil {
        print("can't type \(c)")
        exit(2)
    }
    var shifted = false
    func setShift(_ on: Bool) {
        let e = CGEvent(keyboardEventSource: nil, virtualKey: 56, keyDown: on)
        e?.flags = on ? .maskShift : []
        post(e)
        shifted = on
        nap(shiftMs)
    }
    for c in args[2] {
        let (code, shift) = KEYS[c]!
        if shift != shifted { setShift(shift) }
        let d = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: true)
        let u = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: false)
        d?.flags = shift ? .maskShift : []
        u?.flags = shift ? .maskShift : []
        post(d)
        nap(holdMs)
        post(u)
        nap(gapMs)
    }
    if shifted { setShift(false) }
default:
    print("usage: helper win | ocr <png> | ocrd | mouse | front | click | scroll | drag | key | type")
    exit(2)
}
