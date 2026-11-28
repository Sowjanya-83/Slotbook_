
document.addEventListener("DOMContentLoaded", () => {
    loadBranches();
    setupBookingForm();
    setupMyBookings();
    setupSlotDashboard();
});


// ==========================================
// COMMON API HELPER
// ==========================================

async function apiRequest(url, options = {}) {
    const response = await fetch(url, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...(options.headers || {})
        }
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(
            data.message || data.error || "Something went wrong."
        );
    }

    return data;
}


// ==========================================
// CUSTOMER HELPERS
// ==========================================

function getCustomerId() {
    const input = document.getElementById("customerId");

    return input
        ? input.value.trim().toUpperCase()
        : "";
}


function customerHeaders(customerId) {
    return {
        "X-User-Id": customerId
    };
}


function showMessage(elementId, message, type = "error") {
    const element = document.getElementById(elementId);

    if (!element) return;

    element.textContent = message;
    element.className = "message " + type;
}


function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, character => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[character]);
}


// ==========================================
// DATE VALIDATION
// ==========================================

function isValidCalendarDate(dateString) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(dateString)) {
        return false;
    }

    const parts = dateString.split("-").map(Number);

    const year = parts[0];
    const month = parts[1];
    const day = parts[2];

    const parsedDate = new Date(year, month - 1, day);

    return (
        parsedDate.getFullYear() === year &&
        parsedDate.getMonth() === month - 1 &&
        parsedDate.getDate() === day
    );
}


// ==========================================
// 1. LOAD BRANCHES
// ==========================================

async function loadBranches() {
    const branchSelect = document.getElementById("branch");

    if (!branchSelect) return;

    try {
        const branches = await apiRequest("/branches");

        branchSelect.innerHTML =
            '<option value="">Select a branch</option>';

        branches.forEach(branch => {
            const option = document.createElement("option");

            option.value = branch.branch_id;

            option.textContent =
                `${branch.branch_name} - ${branch.city}`;

            branchSelect.appendChild(option);
        });

        console.log("Branches loaded successfully:", branches);

    } catch (error) {
        console.error("Branch loading error:", error);

        branchSelect.innerHTML =
            '<option value="">Unable to load branches</option>';
    }
}


// ==========================================
// 2. AVAILABLE TIME SLOTS
// ==========================================

async function loadAvailableSlots() {
    const branchSelect = document.getElementById("branch");
    const dateInput = document.getElementById("bookingDate");
    const slotSelect = document.getElementById("slotTime");

    if (!branchSelect || !dateInput || !slotSelect) return;

    const branchId = branchSelect.value;
    const date = dateInput.value;

    if (!branchId) {
        showMessage("bookingMessage", "Please select a branch.");
        return;
    }

    if (!date) {
        showMessage("bookingMessage", "Please select an appointment date.");
        return;
    }

    if (!isValidCalendarDate(date)) {
        showMessage("bookingMessage", "Please enter a valid date.");
        return;
    }

    slotSelect.innerHTML =
        '<option value="">Loading time slots...</option>';

    try {
        const data = await apiRequest(
            `/available-slots?branch_id=${encodeURIComponent(branchId)}&date=${encodeURIComponent(date)}`
        );

        slotSelect.innerHTML =
            '<option value="">Select a time slot</option>';

        const slots = data.slots || [];

        if (slots.length === 0) {
            slotSelect.innerHTML =
                '<option value="">No slots available for this date</option>';

            showMessage(
                "bookingMessage",
                "The branch is closed or has no working slots on this date."
            );

            return;
        }

        // Display all slots, including full slots.
        // Full slots can be selected for automatic waitlisting.

        slots.forEach(slot => {
            const option = document.createElement("option");

            option.value = slot.slot_time;

            if (Number(slot.free_places) > 0) {
                option.textContent =
                    `${slot.slot_time} (${slot.free_places} places available)`;
            } else {
                option.textContent =
                    `${slot.slot_time} - FULL (Automatic Waitlist)`;
            }

            slotSelect.appendChild(option);
        });

        showMessage(
            "bookingMessage",
            "Available time slots loaded successfully.",
            "success"
        );

    } catch (error) {
        console.error("Slot loading error:", error);

        slotSelect.innerHTML =
            '<option value="">Unable to load slots</option>';

        showMessage("bookingMessage", error.message);
    }
}


// ==========================================
// 3. BOOK APPOINTMENT
// ==========================================

function setupBookingForm() {
    const form = document.getElementById("bookingForm");
    const checkSlotsBtn = document.getElementById("checkSlotsBtn");

    if (!form) return;

    if (checkSlotsBtn) {
        checkSlotsBtn.addEventListener("click", loadAvailableSlots);
    }

    form.addEventListener("submit", async event => {
        event.preventDefault();

        const customerId = getCustomerId();
        const branchId = document.getElementById("branch").value;
        const bookingDate = document.getElementById("bookingDate").value;
        const slotTime = document.getElementById("slotTime").value;

        if (!customerId || !branchId || !bookingDate || !slotTime) {
            showMessage("bookingMessage", "Please fill in all fields.");
            return;
        }

        if (!isValidCalendarDate(bookingDate)) {
            showMessage("bookingMessage", "Please enter a valid date.");
            return;
        }

        const bookButton = document.getElementById("bookBtn");

        bookButton.disabled = true;
        bookButton.textContent = "Booking...";

        try {
            const data = await apiRequest("/book", {
                method: "POST",
                headers: customerHeaders(customerId),
                body: JSON.stringify({
                    branch_id: branchId,
                    booking_date: bookingDate,
                    slot_time: slotTime
                })
            });

            // Display different messages for booking and waitlisting.

            if (data.status === "WAITLISTED") {
                showMessage(
                    "bookingMessage",
                    `The slot is full. You have been added to the waitlist. Your position is ${data.position}.`,
                    "warning"
                );
            } else {
                showMessage(
                    "bookingMessage",
                    data.message ||
                    `Appointment booked successfully! Booking ID: ${data.booking_id}`,
                    "success"
                );
            }

            form.reset();

            await loadBranches();

            document.getElementById("slotTime").innerHTML =
                '<option value="">Select a time slot</option>';

        } catch (error) {
            showMessage("bookingMessage", error.message);

        } finally {
            bookButton.disabled = false;
            bookButton.textContent = "Book Appointment";
        }
    });
}


// ==========================================
// 4. MY BOOKINGS
// ==========================================

function setupMyBookings() {
    const form = document.getElementById("myBookingsForm");

    if (!form) return;

    form.addEventListener("submit", async event => {
        event.preventDefault();
        await loadMyBookings();
    });
}


// LOAD CUSTOMER BOOKINGS

async function loadMyBookings() {
    const customerId = getCustomerId();

    if (!customerId) {
        showMessage("bookingMessage", "Please enter your Customer ID.");
        return;
    }

    try {
        showMessage(
            "bookingMessage",
            "Loading your appointments...",
            "info"
        );

        const data = await apiRequest("/my-bookings-data", {
            headers: customerHeaders(customerId)
        });

        displayBookings(data.bookings || []);
        displayWaitlist(data.waitlist || []);

        showMessage(
            "bookingMessage",
            "Booking details loaded successfully.",
            "success"
        );

    } catch (error) {
        console.error("My bookings error:", error);
        showMessage("bookingMessage", error.message);
    }
}


// DISPLAY APPOINTMENT HISTORY

function displayBookings(bookings) {
    const container = document.getElementById("bookingsList");

    if (!container) return;

    if (bookings.length === 0) {
        container.innerHTML = `
            <p class="empty-message">
                No appointment history found.
            </p>
        `;
        return;
    }

    // Show latest appointment dates first.

    const sortedBookings = [...bookings].sort((a, b) => {
        const dateA = `${a.booking_date} ${a.slot_time}`;
        const dateB = `${b.booking_date} ${b.slot_time}`;

        return dateB.localeCompare(dateA);
    });

    container.innerHTML = `
        <div class="table-container">
            <table class="customer-table">

                <thead>
                    <tr>
                        <th>Booking ID</th>
                        <th>Branch ID</th>
                        <th>Appointment Date</th>
                        <th>Time</th>
                        <th>Status</th>
                        <th>Action</th>
                    </tr>
                </thead>

                <tbody>
                    ${sortedBookings.map(booking => `
                        <tr>
                            <td>${escapeHTML(booking.booking_id)}</td>
                            <td>${escapeHTML(booking.branch_id)}</td>
                            <td>${escapeHTML(booking.booking_date)}</td>
                            <td>${escapeHTML(booking.slot_time)}</td>

                            <td>
                                <span class="status ${escapeHTML(
                                    String(booking.status || "").toLowerCase()
                                )}">
                                    ${escapeHTML(booking.status)}
                                </span>
                            </td>

                            <td>
                                ${createCustomerActions(booking)}
                            </td>
                        </tr>
                    `).join("")}
                </tbody>

            </table>
        </div>
    `;

    container.querySelectorAll(".cancel-booking-btn").forEach(button => {
        button.addEventListener("click", () => {
            cancelBooking(button.dataset.id);
        });
    });

    container.querySelectorAll(".reschedule-booking-btn").forEach(button => {
        button.addEventListener("click", () => {
            rescheduleBooking(button.dataset.id);
        });
    });
}


// CUSTOMER ACTION BUTTONS

function createCustomerActions(booking) {
    if (booking.status !== "BOOKED") {
        return "<span>No action available</span>";
    }

    const bookingId = escapeHTML(booking.booking_id);

    return `
        <button
            type="button"
            class="customer-action-btn cancel-booking-btn"
            data-id="${bookingId}">
            Cancel
        </button>

        <button
            type="button"
            class="customer-action-btn reschedule-booking-btn"
            data-id="${bookingId}">
            Reschedule
        </button>
    `;
}


// ==========================================
// 5. WAITLIST
// ==========================================

function displayWaitlist(waitlist) {
    const container = document.getElementById("waitlistList");

    if (!container) return;

    if (waitlist.length === 0) {
        container.innerHTML = `
            <p class="empty-message">
                You are not currently on any waitlist.
            </p>
        `;
        return;
    }

    container.innerHTML = `
        <div class="table-container">
            <table class="customer-table">

                <thead>
                    <tr>
                        <th>Waitlist ID</th>
                        <th>Branch ID</th>
                        <th>Appointment Date</th>
                        <th>Time</th>
                        <th>Position</th>
                    </tr>
                </thead>

                <tbody>
                    ${waitlist.map(item => `
                        <tr>
                            <td>${escapeHTML(item.waitlist_id)}</td>
                            <td>${escapeHTML(item.branch_id)}</td>
                            <td>${escapeHTML(item.booking_date)}</td>
                            <td>${escapeHTML(item.slot_time)}</td>
                            <td>${escapeHTML(item.position)}</td>
                        </tr>
                    `).join("")}
                </tbody>

            </table>
        </div>
    `;
}


// ==========================================
// 6. CANCEL APPOINTMENT
// ==========================================

async function cancelBooking(bookingId) {
    const customerId = getCustomerId();

    if (!confirm("Are you sure you want to cancel this appointment?")) {
        return;
    }

    try {
        showMessage(
            "bookingMessage",
            "Cancelling appointment...",
            "info"
        );

        const data = await apiRequest("/cancel", {
            method: "POST",
            headers: customerHeaders(customerId),
            body: JSON.stringify({
                booking_id: bookingId
            })
        });

        await loadMyBookings();

        showMessage(
            "bookingMessage",
            data.message || "Appointment cancelled successfully.",
            "success"
        );

    } catch (error) {
        console.error("Cancellation error:", error);
        showMessage("bookingMessage", error.message);
    }
}


// ==========================================
// 7. RESCHEDULE APPOINTMENT
// ==========================================

async function rescheduleBooking(bookingId) {
    const customerId = getCustomerId();

    if (!customerId) {
        showMessage("bookingMessage", "Please enter your Customer ID.");
        return;
    }

    // Ask for new date.

    const newDate = prompt(
        "Enter new appointment date (YYYY-MM-DD):"
    );

    if (newDate === null) return;

    const trimmedDate = newDate.trim();

    if (!isValidCalendarDate(trimmedDate)) {
        alert("Please enter a valid calendar date in YYYY-MM-DD format.");
        return;
    }

    // Ask for new time.

    const newTime = prompt(
        "Enter new appointment time (HH:MM):"
    );

    if (newTime === null) return;

    const trimmedTime = newTime.trim();

    if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(trimmedTime)) {
        alert("Please enter a valid time in HH:MM format.");
        return;
    }

    try {
        showMessage(
            "bookingMessage",
            "Rescheduling your appointment...",
            "info"
        );

        const data = await apiRequest("/reschedule", {
            method: "POST",
            headers: customerHeaders(customerId),
            body: JSON.stringify({
                booking_id: bookingId,
                new_date: trimmedDate,
                new_time: trimmedTime
            })
        });

        // Fetch latest records from Flask.

        const updatedData = await apiRequest("/my-bookings-data", {
            headers: customerHeaders(customerId)
        });

        // Update both tables.

        displayBookings(updatedData.bookings || []);
        displayWaitlist(updatedData.waitlist || []);

        showMessage(
            "bookingMessage",
            `Appointment rescheduled successfully! New Booking ID: ${data.new_booking_id}`,
            "success"
        );

    } catch (error) {
        console.error("Rescheduling error:", error);
        showMessage("bookingMessage", error.message);
    }
}


// ==========================================
// 8. SLOT DASHBOARD
// ==========================================

function setupSlotDashboard() {
    const button = document.getElementById("viewSlotBtn");

    if (!button) return;

    button.addEventListener("click", async () => {
        const branchId = document.getElementById("branch").value;
        const date = document.getElementById("bookingDate").value;
        const slotTime = document.getElementById("slotTime").value;

        if (!branchId || !date || !slotTime) {
            showMessage(
                "slotMessage",
                "Please select a branch, date and time slot."
            );
            return;
        }

        try {
            const data = await apiRequest(
                `/slot-view?branch_id=${encodeURIComponent(branchId)}&date=${encodeURIComponent(date)}&slot_time=${encodeURIComponent(slotTime)}`
            );

            const container = document.getElementById("slotDetails");

            if (!container) return;

            container.innerHTML = "";

            const heading = document.createElement("h3");
            heading.textContent = `Slot Details - ${slotTime}`;

            const bookingInfo = document.createElement("p");
            bookingInfo.textContent =
                `Bookings: ${(data.bookings || []).length}`;

            const waitlistInfo = document.createElement("p");
            waitlistInfo.textContent =
                `Waitlist: ${(data.waitlist || []).length}`;

            container.append(
                heading,
                bookingInfo,
                waitlistInfo
            );

            showMessage(
                "slotMessage",
                "Slot details loaded successfully.",
                "success"
            );

        } catch (error) {
            showMessage("slotMessage", error.message);
        }
    });
}
