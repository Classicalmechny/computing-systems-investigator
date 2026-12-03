// usage: winid <OwnerName> [title-substring]  -> prints the id of the largest normal window
import CoreGraphics
let args = CommandLine.arguments
let owner = args[1]; let sub = args.count > 2 ? args[2] : ""
let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as! [[String: Any]]
var best = (0, 0.0)
for w in list where (w[kCGWindowOwnerName as String] as? String) == owner && (w[kCGWindowLayer as String] as? Int) == 0 {
  let title = (w[kCGWindowName as String] as? String) ?? ""
  if !sub.isEmpty && !title.contains(sub) { continue }
  let b = w[kCGWindowBounds as String] as! [String: Double]
  let a = b["Width"]! * b["Height"]!
  if a > best.1 { best = (w[kCGWindowNumber as String] as! Int, a) }
}
print(best.0)
