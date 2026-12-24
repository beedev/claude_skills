import os
import ssl

import pg8000.native


def connect():
    tls = ssl.create_default_context()          # a real app verifies with Amazon's RDS certificate bundle
    tls.check_hostname, tls.verify_mode = False, ssl.CERT_NONE
    return pg8000.native.Connection(os.environ["DB_USER"], host=os.environ["DB_HOST"], port=int(os.environ["DB_PORT"]),
                                    database=os.environ["DB_NAME"], password=os.environ["DB_PASSWORD"], timeout=10, ssl_context=tls)
