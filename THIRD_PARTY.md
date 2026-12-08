# Third-party code

| Component | Version | License | How it is used |
| --- | --- | --- | --- |
| [ethers.js](https://github.com/ethers-io/ethers.js) | 6.13.4 | MIT | vendored as `web/vendor/ethers.umd.min.js`; license text kept in `web/vendor/ethers.LICENSE` |
| [web3.py](https://github.com/ethereum/web3.py) | 8.x | MIT | deploy, tests and scripts (dependency, not vendored) |
| [py-solc-x](https://github.com/iamdefinitelyahuman/py-solc-x) | 2.x | MIT | compiles the contracts locally (dependency, not vendored) |
| [Flask](https://github.com/pallets/flask) | 3.x | BSD-3-Clause | the example paid API (dependency, not vendored) |

No source code was copied from the QDay starter kit or from other hackathon submissions. The
contracts, tests, scripts and web app in this repository were written for Aevum Builder Challenge #1
during the build window (16 Nov – 11 Dec 2026).
