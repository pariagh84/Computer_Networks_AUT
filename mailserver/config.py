"""Run the same server with independent domain and storage settings."""
import argparse
import math
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    domain: str
    host: str = '0.0.0.0'
    port: int = 2525
    data_dir: Path = Path('data')
    name_server: str | None = None
    timeout: float = 10.0

    def __post_init__(self) -> None:
        domain = self.domain.rstrip('.').lower()
        if not domain or '@' in domain or any(c.isspace() for c in domain):
            raise ValueError('Invalid domain')
        if (type(self.port) is not int or not 0 <= self.port <= 65535
                or not math.isfinite(self.timeout) or self.timeout <= 0):
            raise ValueError('Invalid port or timeout')
        object.__setattr__(self, 'domain', domain)
        object.__setattr__(self, 'data_dir', Path(self.data_dir))

    @property
    def database_path(self) -> Path:
        return self.data_dir / 'minimail.db'


def parse_config(argv: list[str] | None = None) -> Config:
    parser = argparse.ArgumentParser(description='MiniMail TCP server')
    parser.add_argument('--domain', default=os.getenv('DOMAIN'),
                        required=not bool(os.getenv('DOMAIN')))
    parser.add_argument('--host', default=os.getenv('HOST', '0.0.0.0'))
    parser.add_argument('--port', type=int, default=os.getenv('PORT', '2525'))
    parser.add_argument('--data-dir', type=Path,
                        default=os.getenv('DATA_DIR', 'data'))
    parser.add_argument('--name-server', default=os.getenv('NAME_SERVER'))
    parser.add_argument('--timeout', type=float,
                        default=os.getenv('SOCKET_TIMEOUT', '10'))
    return Config(**vars(parser.parse_args(argv)))
