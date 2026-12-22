import Foundation
import Vision

struct TextRegion: Encodable {
    let text: String
    let x: Double
    let y: Double
    let width: Double
    let height: Double
}

let data = FileHandle.standardInput.readDataToEndOfFile()
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
let supported = try request.supportedRecognitionLanguages()
request.recognitionLanguages = ["ko-KR", "en-US"].filter { supported.contains($0) }
try VNImageRequestHandler(data: data, options: [:]).perform([request])
let regions = (request.results ?? []).compactMap { observation -> TextRegion? in
    guard let candidate = observation.topCandidates(1).first else { return nil }
    let bounds = observation.boundingBox
    return TextRegion(text: candidate.string, x: bounds.minX, y: 1 - bounds.maxY,
                      width: bounds.width, height: bounds.height)
}
FileHandle.standardOutput.write(try JSONEncoder().encode(regions))
