import argparse

import uvicorn

from microservices.common import settings


SERVICES = {
    "gateway": ("gateway.main:app", settings.gateway_port),
    "auth_membership": ("microservices.auth_membership.main:app", settings.auth_port),
    "catalogue": ("microservices.catalogue.main:app", settings.catalogue_port),
    "circulation": ("microservices.circulation.main:app", settings.circulation_port),
    "fine_management": ("microservices.fine_management.main:app", settings.fine_port),
    "reporting": ("microservices.reporting.main:app", settings.reporting_port),
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Start one library service")
    parser.add_argument("service", choices=SERVICES)
    service_name = parser.parse_args().service
    app_path, port = SERVICES[service_name]
    uvicorn.run(app_path, host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
