<template>
	<div class="flex flex-col bg-white rounded w-full py-6 px-4 border-none">
		<h2 class="text-lg font-bold text-gray-900">
			{{ __("Hey, {0} 👋", [employee?.data?.first_name]) }}
		</h2>

		<template v-if="settings.data?.allow_employee_checkin_from_mobile_app">
			<div class="font-medium text-sm text-gray-500 mt-1.5" v-if="lastLog">
				<span>{{ __("Last {0} was at {1}", [__(lastLogType), formatTimestamp(lastLog.time)]) }}</span>
				<span class="whitespace-pre"> &middot; </span>
				<router-link :to="{ name: 'EmployeeCheckinListView' }" v-slot="{ navigate }">
					<span @click="navigate" class="underline">View List</span>
				</router-link>
			</div>
			<Button
				class="mt-4 mb-1 drop-shadow-sm py-5 text-base"
				id="open-checkin-modal"
				@click="handleEmployeeCheckin"
			>
				<template #prefix>
					<FeatherIcon
						:name="nextAction.action === 'IN' ? 'arrow-right-circle' : 'arrow-left-circle'"
						class="w-4"
					/>
				</template>
				{{ nextAction.label }}
			</Button>
		</template>

		<div v-else class="font-medium text-sm text-gray-500 mt-1.5">
			{{ dayjs().format("ddd, D MMMM, YYYY") }}
		</div>
	</div>

	<ion-modal
		v-if="settings.data?.allow_employee_checkin_from_mobile_app"
		ref="modal"
		trigger="open-checkin-modal"
		:initial-breakpoint="1"
		:breakpoints="[0, 1]"
		@didDismiss="onModalDismiss"
	>
		<div class="w-full flex flex-col items-center justify-center gap-5 p-4 mb-5">
			<div class="flex flex-col gap-1.5 mt-2 items-center justify-center">
				<div class="font-bold text-xl">
					{{ dayjs(checkinTimestamp).format("hh:mm:ss a") }}
				</div>
				<div class="font-medium text-gray-500 text-sm">
					{{ dayjs().format("D MMM, YYYY") }}
				</div>
			</div>

			<!-- Selfie Capture Section -->
			<template v-if="settings.data?.capture_selfie_on_checkin">
				<!-- Camera Feed (live preview) -->
				<div v-if="isCameraActive && !selfieCaptured" class="w-full flex flex-col gap-3">
					<div class="relative w-full rounded-lg overflow-hidden bg-black" style="aspect-ratio: 4/3;">
						<video
							ref="videoElement"
							autoplay
							playsinline
							muted
							class="w-full h-full object-cover"
						></video>
						<canvas ref="canvasElement" class="hidden"></canvas>
					</div>
					<Button
						variant="solid"
						class="w-full py-4 text-sm"
						@click="captureSelfie"
					>
						<template #prefix>
							<FeatherIcon name="camera" class="w-4" />
						</template>
						{{ __("Take Photo") }}
					</Button>
				</div>

				<!-- Captured Selfie Preview -->
				<div v-if="selfieCaptured && selfieImageDataUrl" class="w-full flex flex-col gap-3">
					<div class="relative w-full rounded-lg overflow-hidden bg-gray-100" style="aspect-ratio: 4/3;">
						<img
							:src="selfieImageDataUrl"
							alt="Captured selfie"
							class="w-full h-full object-cover"
						/>
					</div>
					<Button
						variant="outline"
						class="w-full py-4 text-sm"
						@click="retakeSelfie"
					>
						<template #prefix>
							<FeatherIcon name="refresh-cw" class="w-4" />
						</template>
						{{ __("Retake Selfie") }}
					</Button>
				</div>

				<!-- Camera starting state -->
				<div v-if="!isCameraActive && !selfieCaptured" class="w-full flex flex-col items-center gap-2">
					<div
						class="w-full rounded-lg bg-gray-100 flex items-center justify-center"
						style="aspect-ratio: 4/3;"
					>
						<span class="text-gray-400 text-sm">{{ __("Starting camera...") }}</span>
					</div>
				</div>
			</template>

			<template v-if="settings.data?.allow_geolocation_tracking">
				<span v-if="locationStatus" class="font-medium text-gray-500 text-sm">
					{{ locationStatus }}
				</span>

				<div class="rounded border-4 translate-z-0 block overflow-hidden w-full h-170">
					<iframe
						width="100%"
						height="170"
						frameborder="0"
						scrolling="no"
						marginheight="0"
						marginwidth="0"
						style="border: 0"
						:src="`https://maps.google.com/maps?q=${latitude},${longitude}&hl=en&z=15&amp;output=embed`"
					>
					</iframe>
				</div>
			</template>

			<Button
				:loading="checkins.insert.loading || isUploadingSelfie"
				:disabled="settings.data?.capture_selfie_on_checkin && !selfieCaptured"
				variant="solid"
				class="w-full py-5 text-sm disabled:bg-gray-700"
				@click="submitLog(nextAction.action)"
			>
				<template v-if="settings.data?.capture_selfie_on_checkin && !selfieCaptured">
					{{ __("Capture Selfie to Continue") }}
				</template>
				<template v-else>
					{{ __("Confirm {0}", [nextAction.label]) }}
				</template>
			</Button>
		</div>
	</ion-modal>
</template>

<script setup>
import { createResource, createListResource, toast, FeatherIcon } from "frappe-ui"
import { computed, inject, ref, nextTick, onMounted, onBeforeUnmount } from "vue"
import { IonModal, modalController } from "@ionic/vue"

import { formatTimestamp } from "@/utils/formatters"
import { FileAttachment } from "@/composables/index"

const DOCTYPE = "Employee Checkin"

const socket = inject("$socket")
const employee = inject("$employee")
const dayjs = inject("$dayjs")
const __ = inject("$translate")
const checkinTimestamp = ref(null)
const latitude = ref(0)
const longitude = ref(0)
const locationStatus = ref("")

// Selfie state
const videoElement = ref(null)
const canvasElement = ref(null)
const isCameraActive = ref(false)
const selfieCaptured = ref(false)
const selfieImageDataUrl = ref(null)
const selfieBlob = ref(null)
const isUploadingSelfie = ref(false)
let mediaStream = null

const settings = createResource({
	url: "hrms.api.get_hr_settings",
	auto: true,
})

const checkins = createListResource({
	doctype: DOCTYPE,
	fields: ["name", "employee", "employee_name", "log_type", "time", "device_id"],
	filters: {
		employee: employee.data.name,
	},
	orderBy: "time desc",
})
checkins.reload()

const lastLog = computed(() => {
	if (checkins.list.loading || !checkins.data) return {}
	return checkins.data[0]
})

const lastLogType = computed(() => {
	return lastLog?.value?.log_type === "IN" ? "check-in" : "check-out"
})

const nextAction = computed(() => {
	return lastLog?.value?.log_type === "IN"
		? { action: "OUT", label: __("Check Out") }
		: { action: "IN", label: __("Check In") }
})

function handleLocationSuccess(position) {
	latitude.value = position.coords.latitude
	longitude.value = position.coords.longitude

	locationStatus.value = [
		__("Latitude: {0}°", [Number(latitude.value).toFixed(5)]),
		__("Longitude: {0}°", [Number(longitude.value).toFixed(5)]),
	].join(", ")
}

function handleLocationError(error) {
	locationStatus.value = "Unable to retrieve your location"
	if (error) locationStatus.value += `: ERROR(${error.code}): ${error.message}`
}

const fetchLocation = () => {
	if (!navigator.geolocation) {
		locationStatus.value = __("Geolocation is not supported by your current browser")
	} else {
		locationStatus.value = __("Locating...")
		navigator.geolocation.getCurrentPosition(handleLocationSuccess, handleLocationError)
	}
}

const handleEmployeeCheckin = () => {
	checkinTimestamp.value = dayjs().format("YYYY-MM-DD HH:mm:ss")

	// Reset selfie state
	selfieCaptured.value = false
	selfieImageDataUrl.value = null
	selfieBlob.value = null

	if (settings.data?.allow_geolocation_tracking) {
		fetchLocation()
	}

	// Auto-start camera if selfie is required
	if (settings.data?.capture_selfie_on_checkin) {
		startCamera()
	}
}

const startCamera = async () => {
	try {
		const constraints = {
			video: {
				facingMode: "user",
				width: { ideal: 1280 },
				height: { ideal: 960 },
			},
		}

		mediaStream = await navigator.mediaDevices.getUserMedia(constraints)

		// Set camera active so the video element renders in the DOM
		isCameraActive.value = true

		// Wait for Vue to render the video element
		await nextTick()

		if (videoElement.value) {
			videoElement.value.srcObject = mediaStream
			// The video has autoplay + playsinline, but call play() as a safety net
			videoElement.value.play().catch(() => {})
		} else {
			// Video element didn't render — clean up the stream
			stopCamera()
		}
	} catch (error) {
		let errorMessage = __("Unable to access camera. Please ensure camera permissions are granted.")
		if (error.name === "NotAllowedError") {
			errorMessage = __("Camera permission denied. Please allow camera access in your browser settings.")
		} else if (error.name === "NotFoundError") {
			errorMessage = __("No camera found on this device.")
		}
		toast({
			title: __("Error"),
			text: errorMessage,
			icon: "alert-circle",
			position: "bottom-center",
			iconClasses: "text-red-500",
		})
	}
}

const stopCamera = () => {
	if (mediaStream) {
		mediaStream.getTracks().forEach((track) => track.stop())
		mediaStream = null
	}
	isCameraActive.value = false
	if (videoElement.value) {
		videoElement.value.srcObject = null
	}
}

const captureSelfie = () => {
	if (!videoElement.value || !canvasElement.value) return

	const video = videoElement.value
	const canvas = canvasElement.value

	if (video.readyState < 2) {
		toast({
			title: __("Error"),
			text: __("Camera is not ready yet. Please wait a moment and try again."),
			icon: "alert-circle",
			position: "bottom-center",
			iconClasses: "text-red-500",
		})
		return
	}

	const context = canvas.getContext("2d")
	canvas.width = video.videoWidth || video.clientWidth
	canvas.height = video.videoHeight || video.clientHeight
	context.drawImage(video, 0, 0, canvas.width, canvas.height)

	canvas.toBlob(
		(blob) => {
			if (blob) {
				selfieBlob.value = blob
				selfieImageDataUrl.value = URL.createObjectURL(blob)
				selfieCaptured.value = true
				stopCamera()
			} else {
				toast({
					title: __("Error"),
					text: __("Failed to capture image. Please try again."),
					icon: "alert-circle",
					position: "bottom-center",
					iconClasses: "text-red-500",
				})
			}
		},
		"image/jpeg",
		0.85
	)
}

const retakeSelfie = () => {
	// Revoke old object URL to avoid memory leaks
	if (selfieImageDataUrl.value) {
		URL.revokeObjectURL(selfieImageDataUrl.value)
	}
	selfieCaptured.value = false
	selfieImageDataUrl.value = null
	selfieBlob.value = null
	startCamera()
}

const onModalDismiss = () => {
	stopCamera()
	// Clean up any object URLs
	if (selfieImageDataUrl.value) {
		URL.revokeObjectURL(selfieImageDataUrl.value)
		selfieImageDataUrl.value = null
	}
	selfieCaptured.value = false
	selfieBlob.value = null
}

const uploadSelfie = async (documentName) => {
	if (!selfieBlob.value || !documentName) return null

	try {
		isUploadingSelfie.value = true
		const timestamp = dayjs().format("YYYY-MM-DD_HH-mm-ss")
		const filename = `selfie_${timestamp}.jpg`

		const file = new File([selfieBlob.value], filename, {
			type: "image/jpeg",
			lastModified: Date.now(),
		})

		const fileAttachment = new FileAttachment(file)
		return await fileAttachment.upload(DOCTYPE, documentName, "custom_selfie")
	} catch (error) {
		toast({
			title: __("Error"),
			text: __("Failed to upload selfie"),
			icon: "alert-circle",
			position: "bottom-center",
			iconClasses: "text-red-500",
		})
		return null
	} finally {
		isUploadingSelfie.value = false
	}
}

const submitLog = async (logType) => {
	const actionLabel = logType === "IN" ? __("Check-in") : __("Check-out")

	checkins.insert.submit(
		{
			employee: employee.data.name,
			log_type: logType,
			time: checkinTimestamp.value,
			latitude: latitude.value,
			longitude: longitude.value,
		},
		{
			async onSuccess(data) {
				// Upload selfie if captured
				if (selfieBlob.value && settings.data?.capture_selfie_on_checkin) {
					let documentName = null
					if (data) {
						if (typeof data === "string") {
							documentName = data
						} else if (data.name) {
							documentName = data.name
						} else if (data.data?.name) {
							documentName = data.data.name
						}
					}

					// Fallback: get from latest checkin
					if (!documentName) {
						await checkins.reload()
						if (checkins.data?.length > 0) {
							documentName = checkins.data[0].name
						}
					}

					if (documentName) {
						await uploadSelfie(documentName)
					}
				}

				// Reset selfie state
				if (selfieImageDataUrl.value) {
					URL.revokeObjectURL(selfieImageDataUrl.value)
				}
				selfieCaptured.value = false
				selfieImageDataUrl.value = null
				selfieBlob.value = null

				modalController.dismiss()
				toast({
					title: __("Success"),
					text: __("{0} successful!", [actionLabel]),
					icon: "check-circle",
					position: "bottom-center",
					iconClasses: "text-green-500",
				})
			},
			onError(error) {
				let messages = error.messages || []

				for (const message of messages) {
					toast({
						title: __("Error"),
						text: message || __("{0} failed!", [actionLabel]),
						icon: "alert-circle",
						position: "bottom-center",
						iconClasses: "text-red-500",
					})
				}
			},
		}
	)
}

onMounted(() => {
	socket.emit("doctype_subscribe", DOCTYPE)
	socket.on("list_update", (data) => {
		if (data.doctype == DOCTYPE) {
			checkins.reload()
		}
	})
})

onBeforeUnmount(() => {
	socket.emit("doctype_unsubscribe", DOCTYPE)
	socket.off("list_update")
	// Stop camera stream if active
	if (mediaStream) {
		mediaStream.getTracks().forEach((track) => track.stop())
		mediaStream = null
	}
})
</script>
