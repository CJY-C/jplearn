import Foundation
import CryptoKit

/// Hash the exact payload bytes, so integrity checks do not depend on JSON re-encoding.
public enum ArchiveCodec {
    private struct Envelope: Codable {
        let checksum: String
        let payload: Data
    }
    public static func encode(_ archive: ExchangeArchive) throws -> Data {
        let payload = try archive.encoded()
        let checksum = SHA256.hash(data: payload).map { String(format: "%02x", $0) }.joined()
        return try ExchangeCoding.encoder().encode(Envelope(checksum: checksum, payload: payload))
    }
    public static func decode(_ data: Data) throws -> ExchangeArchive {
        guard data.count <= 70_000_000 else { throw LearningError.invalid("文件过大，未导入。") }
        // Older record exports and the local recovery copy use the unwrapped
        // event format. Do not treat a damaged checksum envelope as that format.
        if let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           object["format"] as? String == "dev.jplearn.events",
           object["checksum"] == nil, object["payload"] == nil {
            return try ExchangeArchive.decode(data)
        }
        let envelope: Envelope
        do { envelope = try ExchangeCoding.decoder().decode(Envelope.self, from: data) }
        catch {
            throw LearningError.invalid("无法读取备份，请选择日语拾阶导出的 .jplearnbackup 或学习记录 JSON 文件。")
        }
        let checksum = SHA256.hash(data: envelope.payload).map { String(format: "%02x", $0) }.joined()
        guard checksum == envelope.checksum else { throw LearningError.invalid("文件完整性检查失败，未导入。") }
        return try ExchangeArchive.decode(envelope.payload)
    }
}
