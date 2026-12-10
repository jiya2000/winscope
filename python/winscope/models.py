"""One snapshot and its process records. None means unavailable, not zero."""
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class ProcessSample:
    pid: int
    name: str = ''
    created_ticks: Optional[int] = None
    cpu_percent: Optional[float] = None
    working_set_bytes: Optional[int] = None
    private_bytes: Optional[int] = None
    read_bytes_delta: Optional[int] = None
    write_bytes_delta: Optional[int] = None
    status: str = 'valid'
    error: str = ''

    def issue(self, message):
        self.status = 'partial'
        self.error = '; '.join(filter(None, [self.error, message]))


@dataclass
class Sample:
    sequence: int
    utc_ms: int
    elapsed_ms: int
    collection_ms: float = 0.0
    cpu_percent: Optional[float] = None
    memory_total_bytes: Optional[int] = None
    memory_available_bytes: Optional[int] = None
    disk_read_bps: Optional[float] = None
    disk_write_bps: Optional[float] = None
    disk_latency_ms: Optional[float] = None
    status: str = 'valid'
    error: str = ''
    processes: List[ProcessSample] = field(default_factory=list)

    def issue(self, message):
        self.status = 'partial'
        self.error = '; '.join(filter(None, [self.error, message]))
