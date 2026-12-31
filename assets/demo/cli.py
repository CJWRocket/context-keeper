"""合成工程，空选择处理待实现。"""
import sys
from exporter import render

if __name__ == "__main__":
    print(render([[name] for name in sys.argv[1:]]))
