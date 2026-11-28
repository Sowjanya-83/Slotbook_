
document.addEventListener("DOMContentLoaded", () => {
    const dateInput = document.getElementById("bookingDate");
    const viewButton = document.getElementById("viewBookingsBtn");
    const message = document.getElementById("staffMessage");
    const bookingSection = document.getElementById("bookingSection");
    const bookingsList = document.getElementById("bookingsList");
    const waitlistList = document.getElementById("waitlistList");

    // Check required HTML elements
    if (!dateInput || !viewButton || !message ||
        !bookingSection || !bookingsList || !waitlistList) {
        console.error("Staff dashboard HTML elements are missing.");
        return;
    }

    // Display messages
    function showMessage(text, type = "info") {
        message.textContent = text;
        message.className = `message ${type}`;
    }

    // Safely escape API values before inserting into HTML
    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[character]);
    }

    // Common API request handler
    async function makeRequest(url, options = {}) {
        const response = await fetch(url, {
            ...options,
            credentials: "same-origin",
            headers: {
                ...(options.headers || {})
            }
        });

        const data = await response.json().catch(() => ({}));

        if (response.status === 401 || response.status === 403) {
            window.location.href = "/staff-login";
            throw new Error("Please login again.");
        }

        if (!response.ok) {
            throw new Error(
                data.message || data.error || "Request failed."
            );
        }

        return data;
    }

    // Load appointments for logged-in staff
    async function loadBookings() {
        const selectedDate = dateInput.value;

        if (!selectedDate) {
            showMessage("Please select an appointment date.", "error");
            return;
        }

        viewButton.disabled = true;
        viewButton.textContent = "Loading...";

        try {
            showMessage("Loading appointments...", "info");

            const data = await makeRequest(
                `/staff-bookings?date=${encodeURIComponent(selectedDate)}`
            );

            displayBookings(data.bookings || []);
            displayWaitlist(data.waitlist || []);

            bookingSection.hidden = false;
            bookingSection.style.display = "block";

            showMessage(
                `${(data.bookings || []).length} appointment(s) loaded successfully.`,
                "success"
            );

        } catch (error) {
            console.error("Loading appointments error:", error);
            showMessage(error.message, "error");

        } finally {
            viewButton.disabled = false;
            viewButton.textContent = "View Appointments";
        }
    }

    // Display customer appointments in table format
    function displayBookings(bookings) {
        if (bookings.length === 0) {
            bookingsList.innerHTML = `
                <p class="empty-message">
                    No appointments found for this date.
                </p>
            `;
            return;
        }

        bookingsList.innerHTML = `
            <div class="table-container">
                <table>
                    <thead>
                        <tr>
                            <th>Booking ID</th>
                            <th>Customer ID</th>
                            <th>Customer Name</th>
                            <th>Time</th>
                            <th>Status</th>
                            <th>Action</th>
                        </tr>
                    </thead>

                    <tbody>
                        ${bookings.map(booking => `
                            <tr>
                                <td>${escapeHTML(booking.booking_id)}</td>
                                <td>${escapeHTML(booking.customer_id)}</td>
                                <td>${escapeHTML(booking.customer_name)}</td>
                                <td>${escapeHTML(booking.slot_time)}</td>
                                <td>
                                    <span class="status ${escapeHTML(
                                        String(booking.status || "").toLowerCase()
                                    )}">
                                        ${escapeHTML(booking.status)}
                                    </span>
                                </td>
                                <td>
                                    ${createActionButtons(booking)}
                                </td>
                            </tr>
                        `).join("")}
                    </tbody>
                </table>
            </div>
        `;

        // Attach Check In button events
        bookingsList.querySelectorAll(".checkin-btn").forEach(button => {
            button.addEventListener("click", () => {
                updateBookingStatus(
                    button.dataset.id,
                    "check-in"
                );
            });
        });

        // Attach No Show button events
        bookingsList.querySelectorAll(".noshow-btn").forEach(button => {
            button.addEventListener("click", () => {
                updateBookingStatus(
                    button.dataset.id,
                    "no-show"
                );
            });
        });
    }

    // Generate action buttons for BOOKED appointments
    function createActionButtons(booking) {
        if (booking.status !== "BOOKED") {
            return `<span>No action available</span>`;
        }

        const bookingId = escapeHTML(booking.booking_id);

        return `
            <button
                type="button"
                class="action-btn checkin-btn"
                data-id="${bookingId}">
                Check In
            </button>

            <button
                type="button"
                class="action-btn noshow-btn"
                data-id="${bookingId}">
                No Show
            </button>
        `;
    }

    // Display waitlist records
    function displayWaitlist(waitlist) {
        if (waitlist.length === 0) {
            waitlistList.innerHTML = `
                <p class="empty-message">
                    No customers are currently on the waitlist.
                </p>
            `;
            return;
        }

        waitlistList.innerHTML = `
            <div class="table-container">
                <table>
                    <thead>
                        <tr>
                            <th>Position</th>
                            <th>Customer ID</th>
                            <th>Customer Name</th>
                            <th>Time</th>
                        </tr>
                    </thead>

                    <tbody>
                        ${waitlist.map(person => `
                            <tr>
                                <td>${escapeHTML(person.position)}</td>
                                <td>${escapeHTML(person.customer_id)}</td>
                                <td>${escapeHTML(person.customer_name)}</td>
                                <td>${escapeHTML(person.slot_time)}</td>
                            </tr>
                        `).join("")}
                    </tbody>
                </table>
            </div>
        `;
    }

    // Check In or mark No Show
    async function updateBookingStatus(bookingId, action) {
        const actionName = action === "check-in"
            ? "check in"
            : "mark as no-show";

        const confirmed = confirm(
            `Are you sure you want to ${actionName} this customer?`
        );

        if (!confirmed) return;

        const endpoint = action === "check-in"
            ? "/check-in"
            : "/no-show";

        try {
            showMessage("Updating appointment status...", "info");

            await makeRequest(endpoint, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    booking_id: bookingId
                })
            });

            showMessage(
                action === "check-in"
                    ? "Customer checked in successfully."
                    : "Customer marked as no-show successfully.",
                "success"
            );

            // Refresh appointment records
            await loadBookings();

        } catch (error) {
            console.error("Status update error:", error);
            showMessage(error.message, "error");
        }
    }

    // Load appointments when button is clicked
    viewButton.addEventListener("click", loadBookings);

    // Set today's date using local date
    if (!dateInput.value) {
        const today = new Date();

        dateInput.value = [
            today.getFullYear(),
            String(today.getMonth() + 1).padStart(2, "0"),
            String(today.getDate()).padStart(2, "0")
        ].join("-");
    }

    // Automatically load today's appointments
    loadBookings();
});
