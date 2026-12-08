// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/**
 * MandatePay — spend-mandated payment rail for autonomous agents on QDay Aevum.
 *
 * A funder keeps the money in its own wallet and approves MandatePay for a total
 * allowance. A human sets an on-chain policy (a "mandate") for an agent key:
 * per-payment cap, daily cap, lifetime cap, expiry, merchant allowlist and an
 * auto-approve threshold. The agent can pay invoices and merchant-signed quotes
 * inside that mandate; anything above the threshold needs the funder's explicit
 * approval transaction first. Revocation is one transaction and instant.
 */

interface IERC20 {
    function transfer(address to, uint256 amount) external returns (bool);
    function transferFrom(address from, address to, uint256 amount) external returns (bool);
    function balanceOf(address account) external view returns (uint256);
    function decimals() external view returns (uint8);
}

contract MandatePay {
    // ---------------------------------------------------------------------
    // Constants and types
    // ---------------------------------------------------------------------

    /// @notice Payments strictly above this value need a funder approval first.
    struct PolicyParams {
        uint128 perTxCap;
        uint128 dailyCap;
        uint128 totalCap;
        uint128 autoApproveUnder;
        uint64 expiresAt;
        bool allowlistOnly;
    }

    struct Policy {
        address funder;
        uint128 perTxCap;
        uint128 dailyCap;
        uint128 totalCap;
        uint128 autoApproveUnder;
        uint128 spentTotal;
        uint128 spentToday;
        uint64 dayStart;
        uint64 expiresAt;
        bool allowlistOnly;
        bool active;
    }

    struct Invoice {
        address merchant;
        address payer; // agent that paid, zero until paid
        uint128 amount;
        uint128 refunded;
        uint64 dueAt; // 0 means no due date
        bool paid;
        bool canceled;
        bytes32 memo;
    }

    /// @notice A merchant-signed price for one specific resource (a pay-per-call quote).
    struct Quote {
        address merchant;
        uint128 amount;
        bytes32 resource;
        uint64 validUntil;
        uint256 nonce;
    }

    struct InvoiceIntent {
        bytes32 orderId;
        uint64 deadline;
    }

    struct QuoteIntent {
        bytes32 quoteHash;
        uint64 deadline;
    }

    bytes32 public constant DOMAIN_NAME_HASH = keccak256("MandatePay");
    bytes32 public constant DOMAIN_VERSION_HASH = keccak256("1");

    bytes32 public constant POLICY_TYPEHASH = keccak256(
        "Policy(address agent,uint128 perTxCap,uint128 dailyCap,uint128 totalCap,uint128 autoApproveUnder,uint64 expiresAt,bool allowlistOnly)"
    );
    bytes32 public constant QUOTE_TYPEHASH = keccak256(
        "Quote(address merchant,uint128 amount,bytes32 resource,uint64 validUntil,uint256 nonce)"
    );
    bytes32 public constant INVOICE_INTENT_TYPEHASH = keccak256("InvoiceIntent(bytes32 orderId,uint64 deadline)");
    bytes32 public constant QUOTE_INTENT_TYPEHASH = keccak256("QuoteIntent(bytes32 quoteHash,uint64 deadline)");

    uint256 public constant DAY = 1 days;

    IERC20 public immutable token;

    // ---------------------------------------------------------------------
    // Storage
    // ---------------------------------------------------------------------

    mapping(address agent => Policy) internal _policies;
    mapping(address agent => mapping(address merchant => bool)) public merchantAllowed;
    mapping(bytes32 orderId => Invoice) internal _invoices;
    mapping(bytes32 quoteHash => bool) public quoteUsed;
    /// @notice agent => actionHash => unix time until which the funder has approved it
    mapping(address agent => mapping(bytes32 actionHash => uint64 validUntil)) public approval;

    uint256 private _locked = 1;
    uint256 public totalSettled; // lifetime volume in token base units

    // ---------------------------------------------------------------------
    // Events
    // ---------------------------------------------------------------------

    event PolicySet(
        address indexed agent,
        address indexed funder,
        uint128 perTxCap,
        uint128 dailyCap,
        uint128 totalCap,
        uint128 autoApproveUnder,
        uint64 expiresAt,
        bool allowlistOnly
    );
    event PolicyRevoked(address indexed agent, address indexed funder);
    event MerchantAllowed(address indexed agent, address indexed merchant, bool allowed);
    event ApprovalGranted(address indexed agent, bytes32 indexed actionHash, uint64 validUntil);
    event InvoiceCreated(bytes32 indexed orderId, address indexed merchant, uint128 amount, uint64 dueAt, bytes32 memo);
    event InvoiceCanceled(bytes32 indexed orderId, address indexed merchant);
    event QuoteUsed(bytes32 indexed quoteHash, address indexed merchant);
    event PaymentSettled(
        bytes32 indexed orderId,
        bytes32 indexed actionHash,
        address indexed agent,
        address merchant,
        address funder,
        uint128 amount,
        uint8 rail // 0 = invoice, 1 = quote
    );
    event Refunded(
        bytes32 indexed orderId, address indexed merchant, address indexed funder, uint128 amount
    );

    error NotFunder();
    error NotMerchant();
    error PolicyActive();
    error PolicyInactive();
    error PolicyExpired();
    error CapExceeded(uint8 cap); // 0 = per tx, 1 = daily, 2 = lifetime
    error MerchantNotAllowed();
    error ApprovalRequired();
    error StaleDeadline();
    error InvoiceUnknown();
    error InvoiceExists();
    error InvoicePaid();
    error InvoiceExpired();
    error InvoiceCanceledAlready();
    error AmountMismatch();
    error QuoteExpired();
    error QuoteUsedAlready();
    error QuoteWrongMerchant();
    error BadSignature();
    error TransferFailed();
    error RefundTooLarge();
    error Reentrancy();
    error ZeroAddress();

    modifier nonReentrant() {
        if (_locked != 1) revert Reentrancy();
        _locked = 2;
        _;
        _locked = 1;
    }

    constructor(address token_) {
        if (token_ == address(0)) revert ZeroAddress();
        token = IERC20(token_);
    }

    // ---------------------------------------------------------------------
    // Human side: policies, allowlist, approvals, revocation
    // ---------------------------------------------------------------------

    /// @notice Set or replace the mandate the caller (funder) gives to `agent`.
    /// @dev Caps are in token base units. `expiresAt` must be in the future.
    function setPolicy(address agent, PolicyParams calldata p) external {
        if (agent == address(0)) revert ZeroAddress();
        if (p.expiresAt <= block.timestamp) revert PolicyExpired();
        Policy storage cur = _policies[agent];
        if (cur.funder != address(0) && cur.funder != msg.sender) revert NotFunder();
        if (p.perTxCap > p.dailyCap) revert CapExceeded(0);
        if (p.dailyCap > p.totalCap) revert CapExceeded(1);

        // A re-issued mandate keeps what was already spent so a funder cannot
        // reset the lifetime budget by editing the policy.
        uint128 spentTotal = cur.spentTotal;
        if (p.totalCap < spentTotal) revert CapExceeded(2);

        _policies[agent] = Policy({
            funder: msg.sender,
            perTxCap: p.perTxCap,
            dailyCap: p.dailyCap,
            totalCap: p.totalCap,
            autoApproveUnder: p.autoApproveUnder,
            spentTotal: spentTotal,
            spentToday: cur.spentToday,
            dayStart: cur.dayStart,
            expiresAt: p.expiresAt,
            allowlistOnly: p.allowlistOnly,
            active: true
        });

        emit PolicySet(
            agent,
            msg.sender,
            p.perTxCap,
            p.dailyCap,
            p.totalCap,
            p.autoApproveUnder,
            p.expiresAt,
            p.allowlistOnly
        );
    }

    /// @notice Kill switch. Any authorization of the agent stops in this transaction.
    function revokePolicy(address agent) external {
        Policy storage p = _policies[agent];
        if (p.funder != msg.sender) revert NotFunder();
        p.active = false;
        emit PolicyRevoked(agent, msg.sender);
    }

    function setMerchant(address agent, address merchant, bool allowed) external {
        Policy storage p = _policies[agent];
        if (p.funder != msg.sender) revert NotFunder();
        merchantAllowed[agent][merchant] = allowed;
        emit MerchantAllowed(agent, merchant, allowed);
    }

    /// @notice Pre-approve one specific payment (an invoice or a quote) for an agent.
    /// @dev `actionHash` is the orderId for invoices and the quote hash for quotes.
    function approvePayment(address agent, bytes32 actionHash, uint64 validUntil) external {
        Policy storage p = _policies[agent];
        if (p.funder != msg.sender) revert NotFunder();
        if (validUntil <= block.timestamp) revert StaleDeadline();
        approval[agent][actionHash] = validUntil;
        emit ApprovalGranted(agent, actionHash, validUntil);
    }

    // ---------------------------------------------------------------------
    // Merchant side: invoices
    // ---------------------------------------------------------------------

    /// @notice Create an invoice. `merchantRef` is the merchant's own id for the bill.
    function createInvoice(bytes32 merchantRef, uint128 amount, uint64 dueAt, bytes32 memo)
        external
        returns (bytes32 orderId)
    {
        orderId = invoiceId(msg.sender, merchantRef);
        Invoice storage inv = _invoices[orderId];
        if (inv.merchant != address(0)) revert InvoiceExists();
        _invoices[orderId] = Invoice({
            merchant: msg.sender,
            payer: address(0),
            amount: amount,
            refunded: 0,
            dueAt: dueAt,
            paid: false,
            canceled: false,
            memo: memo
        });
        emit InvoiceCreated(orderId, msg.sender, amount, dueAt, memo);
    }

    function cancelInvoice(bytes32 orderId) external {
        Invoice storage inv = _invoices[orderId];
        if (inv.merchant == address(0)) revert InvoiceUnknown();
        if (inv.merchant != msg.sender) revert NotMerchant();
        if (inv.paid) revert InvoicePaid();
        if (inv.canceled) revert InvoiceCanceledAlready();
        inv.canceled = true;
        emit InvoiceCanceled(orderId, msg.sender);
    }

    /// @notice Agent pays an invoice from the funder's wallet, inside its mandate.
    function payInvoice(bytes32 orderId) external nonReentrant {
        _payInvoice(orderId, msg.sender);
    }

    /// @notice Relayer path: the agent signed an InvoiceIntent, someone else pays gas.
    function payInvoiceFor(InvoiceIntent calldata intent, address agent, bytes calldata signature)
        external
        nonReentrant
    {
        if (intent.deadline < block.timestamp) revert StaleDeadline();
        bytes32 digest = keccak256(
            abi.encodePacked(
                "\x19\x01",
                domainSeparator(),
                keccak256(abi.encode(INVOICE_INTENT_TYPEHASH, intent.orderId, intent.deadline))
            )
        );
        if (_recover(digest, signature) != agent) revert BadSignature();
        _payInvoice(intent.orderId, agent);
    }

    /// @notice Merchant returns (part of) a payment. Restores the agent's budget.
    function refund(bytes32 orderId, uint128 amount) external nonReentrant {
        Invoice storage inv = _invoices[orderId];
        if (inv.merchant == address(0)) revert InvoiceUnknown();
        if (inv.merchant != msg.sender) revert NotMerchant();
        if (!inv.paid) revert InvoicePaid();
        if (amount == 0 || uint256(inv.refunded) + amount > inv.amount) revert RefundTooLarge();

        Policy storage p = _policies[inv.payer];
        inv.refunded += amount;
        if (p.funder != address(0)) {
            p.spentTotal = p.spentTotal > amount ? p.spentTotal - amount : 0;
            p.spentToday = p.spentToday > amount ? p.spentToday - amount : 0;
        }
        totalSettled -= amount;

        // The merchant must have approved MandatePay to pull the refund back.
        if (!token.transferFrom(msg.sender, p.funder, amount)) revert TransferFailed();
        emit Refunded(orderId, msg.sender, p.funder, amount);
    }

    // ---------------------------------------------------------------------
    // Merchant side: signed quotes (pay per call, x402 style)
    // ---------------------------------------------------------------------

    /// @notice Agent pays a merchant-signed quote directly.
    function payQuote(Quote calldata q, bytes calldata merchantSignature) external nonReentrant {
        _payQuote(q, merchantSignature, msg.sender);
    }

    /// @notice Relayer path for quotes: agent signs a QuoteIntent, relayer pays gas.
    function payQuoteFor(
        Quote calldata q,
        bytes calldata merchantSignature,
        address agent,
        QuoteIntent calldata intent,
        bytes calldata agentSignature
    ) external nonReentrant {
        if (intent.deadline < block.timestamp) revert StaleDeadline();
        if (intent.quoteHash != quoteHash(q)) revert BadSignature();
        bytes32 digest = keccak256(
            abi.encodePacked(
                "\x19\x01",
                domainSeparator(),
                keccak256(abi.encode(QUOTE_INTENT_TYPEHASH, intent.quoteHash, intent.deadline))
            )
        );
        if (_recover(digest, agentSignature) != agent) revert BadSignature();
        _payQuote(q, merchantSignature, agent);
    }

    // ---------------------------------------------------------------------
    // Internal settlement
    // ---------------------------------------------------------------------

    function _payInvoice(bytes32 orderId, address agent) internal {
        Invoice storage inv = _invoices[orderId];
        if (inv.merchant == address(0)) revert InvoiceUnknown();
        if (inv.canceled) revert InvoiceCanceledAlready();
        if (inv.paid) revert InvoicePaid();
        if (inv.dueAt != 0 && block.timestamp > inv.dueAt) revert InvoiceExpired();

        inv.paid = true;
        inv.payer = agent;

        _settle(agent, inv.merchant, inv.amount, orderId, 0);
    }

    function _payQuote(Quote calldata q, bytes calldata merchantSignature, address agent) internal {
        if (q.validUntil < block.timestamp) revert QuoteExpired();
        bytes32 qh = quoteHash(q);
        if (quoteUsed[qh]) revert QuoteUsedAlready();
        if (_recover(_typedDigest(qh), merchantSignature) != q.merchant) revert BadSignature();

        quoteUsed[qh] = true;
        emit QuoteUsed(qh, q.merchant);

        _settle(agent, q.merchant, q.amount, qh, 1);
    }

    function _settle(address agent, address merchant, uint128 amount, bytes32 actionHash, uint8 rail) internal {
        Policy storage p = _policies[agent];
        if (!p.active) revert PolicyInactive();
        if (block.timestamp > p.expiresAt) revert PolicyExpired();
        if (amount == 0) revert AmountMismatch();
        if (amount > p.perTxCap) revert CapExceeded(0);
        if (p.allowlistOnly && !merchantAllowed[agent][merchant]) revert MerchantNotAllowed();

        if (block.timestamp >= uint256(p.dayStart) + DAY) {
            p.dayStart = uint64(block.timestamp);
            p.spentToday = 0;
        }
        if (uint256(p.spentToday) + amount > p.dailyCap) revert CapExceeded(1);
        if (uint256(p.spentTotal) + amount > p.totalCap) revert CapExceeded(2);

        if (amount > p.autoApproveUnder) {
            if (approval[agent][actionHash] < block.timestamp) revert ApprovalRequired();
            approval[agent][actionHash] = 0; // single use
        }

        p.spentToday += amount;
        p.spentTotal += amount;
        totalSettled += amount;

        if (!token.transferFrom(p.funder, merchant, amount)) revert TransferFailed();
        emit PaymentSettled(actionHash, actionHash, agent, merchant, p.funder, amount, rail);
    }

    // ---------------------------------------------------------------------
    // Views
    // ---------------------------------------------------------------------

    function domainSeparator() public view returns (bytes32) {
        return keccak256(
            abi.encode(
                keccak256("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"),
                DOMAIN_NAME_HASH,
                DOMAIN_VERSION_HASH,
                block.chainid,
                address(this)
            )
        );
    }

    function quoteHash(Quote calldata q) public pure returns (bytes32) {
        return keccak256(abi.encode(QUOTE_TYPEHASH, q.merchant, q.amount, q.resource, q.validUntil, q.nonce));
    }

    function invoiceId(address merchant, bytes32 merchantRef) public pure returns (bytes32) {
        return keccak256(abi.encode(merchant, merchantRef));
    }

    function policyOf(address agent) external view returns (Policy memory) {
        return _policies[agent];
    }

    function invoiceOf(bytes32 orderId) external view returns (Invoice memory) {
        return _invoices[orderId];
    }

    /// @notice How much the agent can still move today, given both caps.
    function headroomToday(address agent) external view returns (uint256) {
        Policy storage p = _policies[agent];
        if (!p.active || block.timestamp > p.expiresAt) return 0;
        uint256 spentToday = block.timestamp >= uint256(p.dayStart) + DAY ? 0 : p.spentToday;
        uint256 byDay = p.dailyCap > spentToday ? p.dailyCap - spentToday : 0;
        uint256 byTotal = p.totalCap > p.spentTotal ? p.totalCap - p.spentTotal : 0;
        return byDay < byTotal ? byDay : byTotal;
    }

    function _typedDigest(bytes32 structHash) internal view returns (bytes32) {
        return keccak256(abi.encodePacked("\x19\x01", domainSeparator(), structHash));
    }

    function _recover(bytes32 digest, bytes calldata signature) internal pure returns (address) {
        if (signature.length != 65) revert BadSignature();
        bytes32 r = bytes32(signature[0:32]);
        bytes32 s = bytes32(signature[32:64]);
        uint8 v = uint8(signature[64]);
        if (v < 27) v += 27;
        address signer = ecrecover(digest, v, r, s);
        if (signer == address(0)) revert BadSignature();
        return signer;
    }
}
