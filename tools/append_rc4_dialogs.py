"""兼容旧入口。按资源键增补 DIALOG，只写新 CSV。"""
from merge_translations import main


if __name__ == "__main__":
    main("DIALOG")
