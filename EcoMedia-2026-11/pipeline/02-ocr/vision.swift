// Apple Vision OCR helper: reads manifest.json (zone id, crop path, language), runs accurate text
// recognition with language correction on every crop and prints line-level results with bounding boxes.
import Foundation
import Vision
struct Crop: Decodable { let zone_id: String; let crop: String; let language: String }
let input = try JSONDecoder().decode([Crop].self, from: Data(contentsOf: URL(fileURLWithPath:"manifest.json")))
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.usesLanguageCorrection = true
let languages = try request.supportedRecognitionLanguages()
for crop in input {
    let start = Date()
    do {
        guard languages.contains(crop.language) else { throw NSError(domain:"Unsupported language",code:1) }
        request.recognitionLanguages = [crop.language]
        try VNImageRequestHandler(url:URL(fileURLWithPath:crop.crop)).perform([request])
        let lines: [[String:Any]] = (request.results ?? []).compactMap { observation in
            guard let candidate = observation.topCandidates(1).first else { return nil }
            let box = observation.boundingBox
            return ["text":candidate.string,"confidence":candidate.confidence,"bbox_vision":[box.minX,box.minY,box.maxX,box.maxY]]
        }
        let result: [String:Any] = ["zone_id":crop.zone_id,"language":crop.language,"seconds":Date().timeIntervalSince(start),
          "revision":request.revision,"lines":lines,"text":lines.compactMap{$0["text"] as? String}.joined(separator:"\n")]
        print(String(decoding:try JSONSerialization.data(withJSONObject:result),as:UTF8.self))
    } catch {
        let result = ["zone_id":crop.zone_id,"error":String(describing:error)]
        print(String(decoding:try JSONSerialization.data(withJSONObject:result),as:UTF8.self))
    }
}
