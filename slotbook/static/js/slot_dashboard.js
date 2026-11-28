
document.addEventListener("DOMContentLoaded", () => {
    const branchSelect = document.getElementById("branch");
    const dateInput = document.getElementById("bookingDate");
    const timeSelect = document.getElementById("slotTime");
    const viewButton = document.getElementById("viewSlotBtn");
    const message = document.getElementById("slotMessage");
    const details = document.getElementById("slotDetails");

    // Display messages
    function showMessage(text, type = "info") {
        message.textContent = text;
        message.className = `message ${type}`;
    }

    // Load branches from Flask API
    async function loadBranches() {
        try {
            const response = await fetch("/branches");

            if (!response.ok) {
                throw new Error("Unable to load branches.");
            }

            const data = await response.json();

            branchSelect.innerHTML =
                '<option value="">Select Branch</option>';

            data.forEach(branch => {
                const option = document.createElement("option");
                option.value = branch.branch_id;
                option.textContent =
                    `${branch.branch_name} - ${branch.city}`;

                branchSelect.appendChild(option);
            });

        } catch (error) {
            showMessage(error.message, "error");
        }
    }

    // Load available time slots
    async function loadTimeSlots() {
        const branchId = branchSelect.value;
        const selectedDate = dateInput.value;

        timeSelect.innerHTML =
            '<option value="">Select Time</option>';

        if (!branchId || !selectedDate) {
            return;
        }

        try {
            const params = new URLSearchParams({
                branch_id: branchId,
                date: selectedDate
            });

            const response = await fetch(
                `/available-slots?${params.toString()}`
            );

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.message || "Unable to load slots.");
            }

            if (!data.slots || data.slots.length === 0) {
                showMessage("No slots available for this date.", "error");
                return;
            }

            data.slots.forEach(slot => {
                const option = document.createElement("option");
                option.value = slot.slot_time;
                option.textContent =
                    `${slot.slot_time} (${slot.free_places} free)`;

                timeSelect.appendChild(option);
            });

            showMessage("Time slots loaded successfully.", "success");

        } catch (error) {
            showMessage(error.message, "error");
        }
    }

    // Display slot information
    async function viewSlotDetails() {
        const branchId = branchSelect.value;
        const selectedDate = dateInput.value;
        const selectedTime = timeSelect.value;

        details.innerHTML = "";

        if (!branchId || !selectedDate || !selectedTime) {
            showMessage("Please select branch, date and time.", "error");
            return;
        }

        try {
            const params = new URLSearchParams({
                branch_id: branchId,
                date: selectedDate
            });

            const slotParams = new URLSearchParams({
                branch_id: branchId,
                date: selectedDate
            });

            const [slotResponse, detailsResponse] = await Promise.all([
                fetch(`/available-slots?${slotParams.toString()}`),
                fetch(`/slot-view?${params.toString()}&slot_time=${encodeURIComponent(selectedTime)}`)
            ]);

            const slotData = await slotResponse.json();
            const bookingData = await detailsResponse.json();

            if (!slotResponse.ok || !detailsResponse.ok) {
                throw new Error("Unable to retrieve slot details.");
            }

            const selectedSlot = (slotData.slots || []).find(
                slot => slot.slot_time === selectedTime
            );

            if (!selectedSlot) {
                showMessage("Selected slot was not found.", "error");
                return;
            }

            const bookings = (bookingData.bookings || []).filter(
                booking => booking.slot_time === selectedTime
            );

            const waitlist = (bookingData.waitlist || []).filter(
                person => person.slot_time === selectedTime
            );

            details.innerHTML = `
                <div class="dashboard-card">
                    <h3>Slot Information</h3>

                    <p><strong>Branch:</strong> ${escapeHTML(branchId)}</p>
                    <p><strong>Date:</strong> ${escapeHTML(selectedDate)}</p>
                    <p><strong>Time:</strong> ${escapeHTML(selectedTime)}</p>

                    <p><strong>Total Places:</strong> ${selectedSlot.total_places}</p>
                    <p><strong>Occupied Places:</strong> ${selectedSlot.occupied_places}</p>
                    <p><strong>Free Places:</strong> ${selectedSlot.free_places}</p>
                </div>

                <div class="dashboard-card">
                    <h3>Booked Customers</h3>
                    ${createBookingTable(bookings)}
                </div>

                <div class="dashboard-card">
                    <h3>Waiting List</h3>
                    ${createWaitlistTable(waitlist)}
                </div>
            `;

            showMessage("Slot details loaded successfully.", "success");

        } catch (error) {
            showMessage(error.message, "error");
        }
    }

    // Create bookings table
    function createBookingTable(bookings) {
        if (bookings.length === 0) {
            return "<p>No customers have booked this slot.</p>";
        }

        return `
            <div class="table-container">
                <table>
                    <thead>
                        <tr>
                            <th>Booking ID</th>
                            <th>Customer</th>
                            <th>Status</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${bookings.map(booking => `
                            <tr>
                                <td>${escapeHTML(booking.booking_id)}</td>
                                <td>${escapeHTML(booking.customer_name)}</td>
                                <td>${escapeHTML(booking.status)}</td>
                            </tr>
                        `).join("")}
                    </tbody>
                </table>
            </div>
        `;
    }

    // Create waitlist table
    function createWaitlistTable(waitlist) {
        if (waitlist.length === 0) {
            return "<p>No customers are waiting for this slot.</p>";
        }

        return `
            <div class="table-container">
                <table>
                    <thead>
                        <tr>
                            <th>Position</th>
                            <th>Customer</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${waitlist.map(person => `
                            <tr>
                                <td>${person.position}</td>
                                <td>${escapeHTML(person.customer_name)}</td>
                            </tr>
                        `).join("")}
                    </tbody>
                </table>
            </div>
        `;
    }

    // Prevent HTML injection when displaying API data
    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[character]);
    }

    // Event listeners
    branchSelect.addEventListener("change", loadTimeSlots);
    dateInput.addEventListener("change", loadTimeSlots);
    viewButton.addEventListener("click", viewSlotDetails);

    // Initial setup
    loadBranches();
});
