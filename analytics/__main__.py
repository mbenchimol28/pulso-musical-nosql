from .refresh_bi import in_mongo, prepare
from .bi_data import extract


if __name__ == "__main__":
    extract(prepare, in_mongo)
