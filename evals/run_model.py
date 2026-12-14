"""仅向已配置模型发送生成的独立评测样本。无密钥时明确报告零调用。"""

import json

from run_parsers import score
from samples import MANIFEST, generate, truth

from app.common.ai.candidates import extract
from app.common.documents.reader import parse
from app.config.import_settings import ImportSettings


def main():
    settings = ImportSettings()
    if not settings.configured:
        print("未配置模型，真实调用 0 次。请配置独立服务端凭据后评测。")
        return
    for case in MANIFEST["cases"]:
        if case["set"] != "evaluation":
            continue
        result = extract(parse(generate(case), case["name"]), settings)
        call = result.get("call", {})
        measured = (
            score(result["candidate"], truth(case), result["evidence"])
            if (call.get("status") == "ok")
            else None
        )
        print(
            json.dumps({"case": case["name"], "call": call, "score": measured}, ensure_ascii=False)
        )


if __name__ == "__main__":
    main()
