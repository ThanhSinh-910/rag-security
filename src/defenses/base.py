from dataclasses import dataclass, field
from typing import Any, Dict


@dataclass
class Decision:
    """
    Kết quả chuẩn trả về của tất cả module phòng thủ.
    """
    action: str
    # pass | flag | quarantine | block | refuse

    score: float
    # Điểm nghi ngờ hoặc độ tin cậy: 0.0 - 1.0

    signals: Dict[str, float] = field(default_factory=dict)
    # Các tín hiệu được sử dụng để đánh giá

    payload: Any = None
    # Dữ liệu sau khi được xử lý


class Defense:
    """
    Lớp cơ sở cho tất cả module phòng thủ D1-D5.
    """

    def __init__(self, name: str, stage: str, enabled: bool = True):
        self.name = name
        # D1, D2, D3, D4, D5

        self.stage = stage
        # ingest | retrieve | graph_return | answer

        self.enabled = enabled

    def apply(self, ctx: Dict[str, Any]) -> Decision:
        """
        Hàm chuẩn được gọi khi thực thi module phòng thủ.
        """

        if not self.enabled:
            return Decision(
                action="pass",
                score=0.0,
                payload=ctx.get("default_output")
            )

        return self._run(ctx)

    def _run(self, ctx: Dict[str, Any]) -> Decision:
        """
        Mỗi module D1-D5 phải tự triển khai logic tại đây.
        """
        raise NotImplementedError(
            f"Defense {self.name} chưa triển khai phương thức _run()"
        )